"""Manage manual backup destinations and remove only unreferenced objects."""

from __future__ import annotations

import shutil
from pathlib import Path
from uuid import uuid4

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.filesystem.operations import rename_without_replacement
from ...database.models import BackupPreferencesRecord, BackupVersionRecord
from ...database.repositories.backup_versions import (
    has_backup_operation,
    list_backup_members,
    list_backup_versions,
    read_backup_collection_object_bytes,
)
from ...database.repositories.storage_locations import find_storage_volume_by_device
from ...schemas.backups import BackupHistoryResponse, BackupRemovalResponse, BackupSettingsRequest, BackupVersionSnapshot
from ...storage.backups import BackupCollectionBinding
from ...storage.media.identity import (
    MediaDirectoryIdentity,
    MediaFileIdentity,
    assert_directory_identity,
    assert_file_identity,
    delete_owned_file,
)
from ...storage.volumes import validate_storage_location_separation
from .service import StorageManagementService


def decode_backup_collection_binding(backup_preferences_record: BackupPreferencesRecord, library_instance_id: str) -> BackupCollectionBinding:
    """Decode saved identities without accessing the disk. Verify ownership before use.

    Args:
        backup_preferences_record: Database ownership and preferences.
        library_instance_id: Library allowed to use the backup.
    """
    backup_directory_fields = backup_preferences_record.backup_directory_identity
    return BackupCollectionBinding(
        Path(backup_preferences_record.backup_directory_path),
        MediaDirectoryIdentity.decode_directory_identity(backup_directory_fields["root"]),
        backup_preferences_record.backup_collection_key,
        library_instance_id,
        MediaDirectoryIdentity.decode_directory_identity(backup_directory_fields["objects"]),
        MediaDirectoryIdentity.decode_directory_identity(backup_directory_fields["versions"]),
    )


def read_backup_history(storage_management_service: StorageManagementService) -> BackupHistoryResponse:
    """Keep previous successful versions visible while their disk is absent.

    Args:
        storage_management_service: Active user library.
    """
    database_transaction_manager = storage_management_service.database_transaction_manager
    with database_transaction_manager.open_read_session() as storage_read_session:
        backup_preferences_record = storage_read_session.get(BackupPreferencesRecord, 1)
        if not backup_preferences_record:
            return BackupHistoryResponse(path=None, online=False, version=0, keep=10, automatic_cleanup=False, versions=[])
        storage_read_session.expunge(backup_preferences_record)
        backup_object_bytes = read_backup_collection_object_bytes(storage_read_session, backup_preferences_record.backup_collection_key)
        try:
            backup_collection_binding = decode_backup_collection_binding(backup_preferences_record, database_transaction_manager.library_instance_id)
        except ValueError:
            backup_collection_binding = None
        backup_volume_record = find_storage_volume_by_device(
            storage_read_session, backup_collection_binding.backup_directory_identity.storage_device_id
        ) if backup_collection_binding else None
        backup_volume_id = backup_volume_record.storage_volume_id if backup_volume_record else None
        backup_version_entries = [
            BackupVersionSnapshot(
                id=backup_version_record.backup_version_id,
                mode=backup_version_record.backup_content_mode,
                created_at_utc=backup_version_record.created_at_utc,
                copied_bytes=backup_version_record.copied_storage_bytes,
            )
            for backup_version_record in list_backup_versions(storage_read_session, backup_preferences_record.backup_collection_key)
        ]
    is_backup_online = False
    if backup_collection_binding:
        try:
            backup_collection_binding.verify_backup_binding()
            is_backup_online = True
        except (ValueError, OSError):
            is_backup_online = False
    return BackupHistoryResponse(
        path=backup_preferences_record.backup_directory_path,
        file_bytes=backup_object_bytes,
        volume_id=backup_volume_id,
        online=is_backup_online,
        version=backup_preferences_record.settings_row_version,
        keep=backup_preferences_record.retained_version_count,
        automatic_cleanup=backup_preferences_record.is_automatic_cleanup_enabled,
        versions=backup_version_entries,
    )


def update_backup_settings(
    storage_management_service: StorageManagementService, backup_settings_request: BackupSettingsRequest
) -> BackupHistoryResponse:
    """Claim an empty destination or select an already owned collection.

    Args:
        storage_management_service: Active user library.
        backup_settings_request: Confirmed target and retention choices.
    """
    database_transaction_manager = storage_management_service.database_transaction_manager
    with storage_management_service.storage_catalog_lock:
        with database_transaction_manager.open_read_session() as storage_read_session:
            current_backup_preferences = storage_read_session.get(BackupPreferencesRecord, 1)
            if (
                current_backup_preferences.settings_row_version if current_backup_preferences else 0
            ) != backup_settings_request.expected_settings_version or has_backup_operation(storage_read_session):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        backup_collection_binding = None
        if backup_settings_request.selected_backup_directory:
            backup_root_path, backup_directory_identity = storage_management_service.verify_directory_selection(
                backup_settings_request.selected_backup_directory, "backup"
            )
            validate_storage_location_separation(backup_root_path, storage_management_service.list_registered_location_roots())
            assert_directory_identity(backup_root_path, backup_directory_identity)
            backup_collection_binding = BackupCollectionBinding.open_backup_collection(
                backup_root_path, source_library_id=database_transaction_manager.library_instance_id
            )
        elif not backup_settings_request.expected_settings_version:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
        with database_transaction_manager.open_write_transaction() as database_write_transaction:
            storage_write_session = database_write_transaction.database_write_session
            backup_preferences_record = storage_write_session.get(BackupPreferencesRecord, 1)
            if (
                backup_preferences_record.settings_row_version if backup_preferences_record else 0
            ) != backup_settings_request.expected_settings_version or has_backup_operation(storage_write_session):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if not backup_preferences_record:
                backup_preferences_record = BackupPreferencesRecord(backup_preferences_id=1)
                storage_write_session.add(backup_preferences_record)
            if backup_collection_binding:
                backup_preferences_record.backup_directory_path = str(backup_collection_binding.backup_root_path)
                backup_preferences_record.backup_directory_identity = {
                    "root": backup_collection_binding.backup_directory_identity.encode_directory_identity(),
                    "objects": backup_collection_binding.object_directory_identity.encode_directory_identity(),
                    "versions": backup_collection_binding.version_directory_identity.encode_directory_identity(),
                }
                backup_preferences_record.backup_collection_key = backup_collection_binding.backup_collection_key
            backup_preferences_record.is_automatic_cleanup_enabled = backup_settings_request.is_automatic_cleanup_enabled
            backup_preferences_record.retained_version_count = backup_settings_request.retained_version_count
            backup_preferences_record.settings_row_version = backup_settings_request.expected_settings_version + 1
    return read_backup_history(storage_management_service)


def measure_backup_capacity(
    storage_management_service: StorageManagementService, destination_root_path: Path, target_directory_identity: MediaDirectoryIdentity
) -> tuple[int, int]:
    """Share the physical volume ledger with import and node writes.

    Args:
        storage_management_service: Owner of live volume grants.
        destination_root_path: Reviewed destination directory.
        target_directory_identity: Expected filesystem identity.
    """
    assert_directory_identity(destination_root_path, target_directory_identity)
    with storage_management_service.database_transaction_manager.open_read_session() as storage_read_session:
        backup_device_id = target_directory_identity.storage_device_id
        backup_volume_record = find_storage_volume_by_device(storage_read_session, backup_device_id)
        storage_volume_id = backup_volume_record.storage_volume_id if backup_volume_record else -1 - backup_device_id
        volume_reserved_bytes = backup_volume_record.volume_reserved_bytes if backup_volume_record else 0
    available_write_bytes = storage_management_service.volume_capacity_manager.update_volume_capacity(
        storage_volume_id, shutil.disk_usage(destination_root_path).free, volume_reserved_bytes
    )
    return storage_volume_id, available_write_bytes


def remove_backup_version(
    storage_management_service: StorageManagementService,
    backup_collection_binding: BackupCollectionBinding,
    backup_version_id: int,
    *,
    is_retention_cleanup: bool = False,
) -> BackupRemovalResponse:
    """Withdraw a verified version before releasing its exclusive objects.

    Args:
        storage_management_service: Owner of the version registry.
        backup_collection_binding: Confirmed collection.
        backup_version_id: Reviewed version.
        is_retention_cleanup: Invoked by a just-committed backup while other jobs are excluded.
    """
    database_transaction_manager = storage_management_service.database_transaction_manager
    with storage_management_service.storage_catalog_lock:
        with database_transaction_manager.open_read_session() as storage_read_session:
            backup_version_record = storage_read_session.get_one(BackupVersionRecord, backup_version_id)
            if backup_version_record.backup_collection_key != backup_collection_binding.backup_collection_key:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            expected_manifest_identity = MediaFileIdentity.decode_file_identity(backup_version_record.backup_manifest_identity)
        backup_manifest_fields = backup_collection_binding.read_backup_manifest(backup_version_id, expected_manifest_identity)
        backup_version_path = backup_collection_binding.resolve_backup_version(backup_version_id)
        withdrawn_version_path = backup_version_path.with_name(".retired-" + uuid4().hex)
        backup_directory_identity = MediaDirectoryIdentity.decode_directory_identity(backup_manifest_fields["directory"])
        backup_dump_identity = MediaFileIdentity.decode_file_identity(backup_manifest_fields["dump"])
        if {version_entry_path.name for version_entry_path in backup_version_path.iterdir()} != {"metadata.dump", "manifest.dpapi"}:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        exclusive_backup_objects = []
        shared_object_count = 0
        with database_transaction_manager.open_write_transaction() as database_write_transaction:
            storage_write_session = database_write_transaction.database_write_session
            if not is_retention_cleanup and has_backup_operation(storage_write_session):
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            backup_version_record = storage_write_session.get_one(BackupVersionRecord, backup_version_id)
            for backup_object_record, is_object_shared in list_backup_members(storage_write_session, backup_version_id):
                if is_object_shared:
                    shared_object_count += 1
                else:
                    exclusive_backup_objects.append(
                        (
                            backup_collection_binding.resolve_backup_object(backup_object_record.backup_object_name),
                            MediaFileIdentity.decode_file_identity(backup_object_record.backup_object_identity),
                            backup_object_record,
                        )
                    )
            storage_write_session.delete(backup_version_record)
            storage_write_session.flush()
            for _, _, backup_object_record in exclusive_backup_objects:
                storage_write_session.delete(backup_object_record)
        try:
            backup_collection_binding.verify_backup_binding()
            assert_directory_identity(backup_version_path, backup_directory_identity)
            assert_file_identity(backup_version_path / "manifest.dpapi", expected_manifest_identity)
            assert_file_identity(backup_version_path / "metadata.dump", backup_dump_identity)
            rename_without_replacement(backup_version_path, withdrawn_version_path)
            for backup_object_path, backup_object_identity, _ in exclusive_backup_objects:
                delete_owned_file(backup_object_path, backup_object_identity, is_absence_allowed=True)
            assert_directory_identity(withdrawn_version_path, backup_directory_identity)
            delete_owned_file(withdrawn_version_path / "metadata.dump", backup_dump_identity)
            delete_owned_file(withdrawn_version_path / "manifest.dpapi", expected_manifest_identity)
            withdrawn_version_path.rmdir()
            is_cleanup_pending = False
        except (ValueError, OSError):
            is_cleanup_pending = True
        return BackupRemovalResponse(shared_count=shared_object_count, cleanup_pending=is_cleanup_pending)
