"""Recover a protected version into an independent, initially quarantined library."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ...core.filesystem.operations import read_json_document
from ...database.connection.transactions import DatabaseTransactionManager
from ...database.models import ManagedFileRecord
from ...database.postgres.credentials import PostgresCredentialStore
from ...database.postgres.recovery import VerifiedRestoreSource
from ...database.repositories.storage_assets import list_storage_assets
from ...storage.backups import read_database_digest, write_restore_checkpoint
from ...storage.library.layout import LibraryStorageLayout
from ...storage.library.postgres import LibraryPostgresManager, read_library_instance_id
from ...storage.media import ManagedMediaPaths, MediaDirectoryIdentity, MediaFileIdentity
from ...storage.media.identity import (
    assert_directory_identity,
    assert_file_identity,
    delete_owned_file,
    read_media_directory_identity,
    read_media_file_identity,
)
from ..assets.tokens import AssetTokenManager
from .backup_plan import BackupOperationPlan
from .execution import copy_storage_member
from .jobs import StorageJobContext, StorageJobResult
from .service import StorageManagementService


@contextmanager
def _open_restore_target(
    library_postgres_manager: LibraryPostgresManager,
    *,
    verified_restore_source: VerifiedRestoreSource | None = None,
    recovery_target_id: str | None = None,
) -> Iterator[DatabaseTransactionManager]:
    """Close both engines before releasing the new server.

    Args:
        library_postgres_manager: Isolated cluster owner.
        verified_restore_source: Present only on first creation.
        recovery_target_id: Newly created library to verify on reopen.
    """
    try:
        library_instance_id, database_connection_settings = library_postgres_manager.open_library_database(
            verified_restore_source=verified_restore_source, recovery_target_id=recovery_target_id
        )
        with DatabaseTransactionManager(
            database_connection_settings,
            library_instance_id=library_instance_id,
            database_read_engine=library_postgres_manager.database_read_engine,
        ) as database_transaction_manager:
            library_postgres_manager.database_read_engine = None
            yield database_transaction_manager
    finally:
        library_postgres_manager.close_library_database()


def _verify_restored_catalog(
    database_transaction_manager: DatabaseTransactionManager,
    target_media_paths: ManagedMediaPaths,
    *,
    backup_content_mode: str,
    expected_asset_count: int,
    expected_file_count: int,
) -> None:
    """Check a restored catalog and each registered member before releasing the target.

    Args:
        database_transaction_manager: Reopened target catalog.
        target_media_paths: Paths within the target directory.
        backup_content_mode: Whether the snapshot includes media.
        expected_asset_count: Number of assets from the verified backup.
        expected_file_count: Number of files from the verified backup.
    """
    with database_transaction_manager.open_read_session() as storage_read_session:
        restored_asset_records = list_storage_assets(storage_read_session)
    if (
        len(restored_asset_records) != expected_asset_count
        or sum(len(storage_asset_record.asset_member_records) for storage_asset_record in restored_asset_records) != expected_file_count
    ):
        raise ValueError("Incomplete restored catalog")
    for storage_asset_record in restored_asset_records:
        for storage_member_record in storage_asset_record.asset_member_records:
            if storage_member_record.is_file_missing != (backup_content_mode == "database"):
                raise ValueError("Unexpected recovery file state")
            if not storage_member_record.is_file_missing:
                restored_member_key = target_media_paths.build_asset_relative_key(
                    storage_asset_record.asset_media_type, storage_asset_record.media_asset_name, storage_member_record.stored_file_name
                )
                assert_file_identity(
                    target_media_paths.resolve_managed_file_path(restored_member_key),
                    MediaFileIdentity.decode_file_identity(storage_member_record.file_identity_fields),
                )


def restore_backup_version(backup_operation_plan: BackupOperationPlan, storage_job_context: StorageJobContext) -> StorageJobResult:
    """Verify data in a new empty root, leaving the source and startup settings untouched.

    Args:
        backup_operation_plan: Reviewed manifest and destination.
        storage_job_context: Restore task with a dedicated worker.
    """
    backup_collection_binding = backup_operation_plan.backup_collection_binding
    backup_manifest_fields = backup_collection_binding.read_backup_manifest(backup_operation_plan.backup_version_id)
    if backup_manifest_fields != backup_operation_plan.backup_manifest_fields:
        raise ValueError("Backup was replaced")
    backup_archive_path = backup_collection_binding.resolve_backup_version(backup_operation_plan.backup_version_id) / "metadata.dump"
    if read_database_digest(backup_archive_path) != backup_manifest_fields["digest"]:
        raise ValueError("Invalid database dump")
    restore_directory_path = backup_operation_plan.restore_directory_path
    assert_directory_identity(restore_directory_path, backup_operation_plan.restore_directory_identity)
    storage_job_context.check_storage_cancellation()
    library_storage_layout = LibraryStorageLayout(restore_directory_path)
    library_postgres_manager = LibraryPostgresManager(library_storage_layout, PostgresCredentialStore())
    restore_marker_path = library_storage_layout.database_directory_path / "restore.pending"
    target_media_paths = ManagedMediaPaths(library_storage_layout)
    with _open_restore_target(
        library_postgres_manager,
        verified_restore_source=VerifiedRestoreSource(backup_archive_path, backup_collection_binding.source_library_id),
    ) as database_transaction_manager:
        recovery_target_id = database_transaction_manager.library_instance_id
        restore_marker_identity = read_media_file_identity(restore_marker_path, is_single_link_required=True)
        StorageManagementService(
            database_transaction_manager,
            restore_directory_path,
            AssetTokenManager("restore", recovery_target_id),
            storage_job_context.media_runtime_service.storage_management_service.runtime_cache_settings,
        )
        if backup_operation_plan.backup_content_mode != "database":
            _restore_backup_members(database_transaction_manager, target_media_paths, backup_operation_plan, storage_job_context)
    restore_checkpoint_fields = {
        "path": str(restore_directory_path),
        "directory": backup_operation_plan.restore_directory_identity.encode_directory_identity(),
        "marker": restore_marker_identity.encode_file_identity(),
        "target": recovery_target_id,
        "backup_version_id": backup_operation_plan.backup_version_id,
        "mode": backup_operation_plan.backup_content_mode,
        "asset_count": backup_manifest_fields["asset_count"],
        "file_count": backup_manifest_fields["file_count"],
    }
    storage_job_context.set_operation_progress("verifying", len(backup_manifest_fields["members"]))
    assert_directory_identity(restore_directory_path, backup_operation_plan.restore_directory_identity)
    if not isinstance(storage_job_context, StorageJobContext):
        write_restore_checkpoint(restore_directory_path, {
            **restore_checkpoint_fields, "collection": backup_manifest_fields["key"], "digest": backup_manifest_fields["digest"]
        })
    with _open_restore_target(library_postgres_manager, recovery_target_id=recovery_target_id) as database_transaction_manager:
        if database_transaction_manager.library_instance_id != recovery_target_id:
            raise ValueError("Restore identity changed")
        _verify_restored_catalog(
            database_transaction_manager, target_media_paths,
            backup_content_mode=backup_operation_plan.backup_content_mode,
            expected_asset_count=backup_manifest_fields["asset_count"],
            expected_file_count=backup_manifest_fields["file_count"],
        )
        storage_job_context.set_operation_progress("committed")
        if read_json_document(restore_marker_path, maximum_document_bytes=1024) != {"target": recovery_target_id}:
            raise ValueError("Restore marker changed")
        if isinstance(storage_job_context, StorageJobContext):
            storage_job_context.record_restore_checkpoint(restore_checkpoint_fields)
        delete_owned_file(restore_marker_path, restore_marker_identity)
    return StorageJobResult(
        {
            "verified": True,
            "backup_version_id": backup_operation_plan.backup_version_id,
            "restored_path": str(restore_directory_path),
            "restored_library_id": recovery_target_id,
            "missing_count": backup_manifest_fields["file_count"] if backup_operation_plan.backup_content_mode == "database" else 0,
        }
    )


def recover_verified_restore(restore_checkpoint_fields: dict) -> dict[str, object]:
    """Recheck a recorded recovery target before reporting its completion after restart.

    Args:
        restore_checkpoint_fields: Committed destination and verification facts.
    """
    restore_directory_path = Path(restore_checkpoint_fields["path"])
    restore_directory_identity = MediaDirectoryIdentity.decode_directory_identity(restore_checkpoint_fields["directory"])
    assert_directory_identity(restore_directory_path, restore_directory_identity)
    library_storage_layout = LibraryStorageLayout(restore_directory_path)
    library_postgres_manager = LibraryPostgresManager(library_storage_layout, PostgresCredentialStore())
    recovery_target_id = restore_checkpoint_fields["target"]
    if read_library_instance_id(library_storage_layout) != recovery_target_id:
        raise ValueError("Restore target changed before verification")
    restore_marker_path = library_storage_layout.database_directory_path / "restore.pending"
    with _open_restore_target(library_postgres_manager, recovery_target_id=recovery_target_id) as database_transaction_manager:
        if database_transaction_manager.library_instance_id != recovery_target_id:
            raise ValueError("Restore identity changed")
        _verify_restored_catalog(
            database_transaction_manager, ManagedMediaPaths(library_storage_layout),
            backup_content_mode=restore_checkpoint_fields["mode"],
            expected_asset_count=restore_checkpoint_fields["asset_count"],
            expected_file_count=restore_checkpoint_fields["file_count"],
        )
        assert_directory_identity(restore_directory_path, restore_directory_identity)
        if restore_marker_path.exists():
            if read_json_document(restore_marker_path, maximum_document_bytes=1024) != {"target": recovery_target_id}:
                raise ValueError("Restore marker changed")
            delete_owned_file(restore_marker_path, MediaFileIdentity.decode_file_identity(restore_checkpoint_fields["marker"]))
    return {
        "verified": True,
        "backup_version_id": restore_checkpoint_fields["backup_version_id"],
        "restored_path": str(restore_directory_path),
        "restored_library_id": recovery_target_id,
        "missing_count": restore_checkpoint_fields["file_count"] if restore_checkpoint_fields["mode"] == "database" else 0,
    }


def _restore_backup_members(
    database_transaction_manager: DatabaseTransactionManager,
    target_media_paths: ManagedMediaPaths,
    backup_operation_plan: BackupOperationPlan,
    storage_job_context: StorageJobContext,
) -> None:
    """Copy each referenced generation and replace its stale physical identity.

    Args:
        database_transaction_manager: New catalog only.
        target_media_paths: Paths validated against the new library.
        backup_operation_plan: Expected member list and object identities.
        storage_job_context: Task owning copy grants.
    """
    with database_transaction_manager.open_read_session() as storage_read_session:
        restored_asset_records = list_storage_assets(storage_read_session)
    backup_members_by_id = {
        backup_member_fields["file_id"]: backup_member_fields
        for backup_member_fields in backup_operation_plan.backup_manifest_fields["members"]
    }
    completed_member_count = 0
    for storage_asset_record in restored_asset_records:
        assert_directory_identity(backup_operation_plan.restore_directory_path, backup_operation_plan.restore_directory_identity)
        restored_asset_path = target_media_paths.resolve_asset_directory(
            storage_asset_record.asset_media_type, storage_asset_record.media_asset_name
        )
        target_media_paths.ensure_media_directory(restored_asset_path)
        target_directory_identity = read_media_directory_identity(restored_asset_path)
        member_identity_updates = []
        for storage_member_record in storage_asset_record.asset_member_records:
            storage_job_context.check_storage_cancellation()
            if completed_member_count % 8 == 0:
                storage_job_context.set_operation_progress("copying", completed_member_count)
            backup_member_fields = backup_members_by_id.pop(storage_member_record.managed_file_id)
            if backup_member_fields["generation"] != storage_member_record.file_generation_number:
                raise ValueError("Inconsistent backup member")
            restored_member_key = target_media_paths.build_asset_relative_key(
                storage_asset_record.asset_media_type, storage_asset_record.media_asset_name, storage_member_record.stored_file_name
            )
            restored_file_identity = copy_storage_member(
                storage_job_context.media_runtime_service,
                storage_job_context.operation_control_state,
                backup_operation_plan.backup_collection_binding.resolve_backup_object(backup_member_fields["object"]),
                target_media_paths.resolve_managed_file_path(restored_member_key),
                MediaFileIdentity.decode_file_identity(backup_member_fields["identity"]),
                target_directory_identity,
                backup_operation_plan.storage_volume_id,
                should_verify_pixels=True,
            )
            member_identity_updates.append(
                {
                    "managed_file_id": storage_member_record.managed_file_id,
                    "managed_file_registered_fingerprint": restored_file_identity.encode_file_identity(),
                    "is_file_missing": False,
                }
            )
            completed_member_count += 1
        if member_identity_updates:
            with database_transaction_manager.open_write_transaction() as database_write_transaction:
                database_write_transaction.database_write_session.bulk_update_mappings(ManagedFileRecord, member_identity_updates)
    if backup_members_by_id:
        raise ValueError("Backup lists unregistered objects")
