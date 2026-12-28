"""Review exactly which physical generations a manual operation affects."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...database.models import BackupPreferencesRecord, BackupVersionRecord
from ...database.repositories.backup_versions import has_backup_operation, list_backup_members, list_backup_objects
from ...database.repositories.storage_assets import StorageAssetSnapshot, list_storage_assets, list_storage_occupants
from ...schemas.backups import BackupImpactRequest, BackupImpactResponse
from ...storage.backups import BackupCollectionBinding
from ...storage.media.identity import MediaDirectoryIdentity, MediaFileIdentity, assert_file_identity
from ...storage.volumes import validate_storage_location_separation
from ..media.runtime import MediaLibraryService
from .collections import decode_backup_collection_binding, measure_backup_capacity


@dataclass(slots=True)
class BackupOperationPlan:
    """Keep untrusted paths out of job requests and restore only reviewed objects."""

    backup_collection_binding: BackupCollectionBinding
    settings_row_version: int
    backup_content_mode: str
    storage_action_kind: str
    candidate_asset_snapshots: list[StorageAssetSnapshot]
    backup_version_id: int | None = None
    backup_manifest_fields: dict = field(default_factory=dict)
    backup_objects_by_file_id: dict[int, dict] = field(default_factory=dict)
    restore_directory_path: Path | None = None
    restore_directory_identity: MediaDirectoryIdentity | None = None
    storage_volume_id: int | None = None
    confirmation_scope_fields: tuple = ()
    restore_checkpoint_fields: dict | None = None

    def check_backup_admission(self, storage_write_session: Session) -> None:
        """Reserve all formal file versions before dumping, without retaining a write transaction.

        Args:
            storage_write_session: Admission transaction.
        """
        backup_preferences_record = storage_write_session.get(BackupPreferencesRecord, 1)
        if (
            not backup_preferences_record
            or backup_preferences_record.settings_row_version != self.settings_row_version
            or has_backup_operation(storage_write_session)
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        if self.storage_action_kind == "backup" and self.backup_content_mode != "database":
            operations_by_asset_id, _ = list_storage_occupants(storage_write_session)
            if any(candidate_asset_snapshot.media_asset_id in operations_by_asset_id for candidate_asset_snapshot in self.candidate_asset_snapshots):
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_OCCUPIED)
            self.check_backup_snapshot(storage_write_session)

    def check_backup_snapshot(self, storage_database_session: Session) -> None:
        """Require the approved media population when starting the exported snapshot.

        Args:
            storage_database_session: Admission or export snapshot.
        """
        if self.backup_content_mode != "database" and self.candidate_asset_snapshots != list_storage_assets(storage_database_session):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)


def inspect_restore_objects(backup_collection_binding: BackupCollectionBinding, backup_manifest_fields: dict) -> tuple[int, list[str]]:
    """Measure required bytes and report missing copies in a single manifest pass.

    Args:
        backup_collection_binding: Verified collection.
        backup_manifest_fields: Protected membership from this version.
    """
    missing_file_names = []
    required_restore_bytes = 0
    for backup_member_fields in backup_manifest_fields["members"]:
        required_restore_bytes += backup_member_fields["identity"]["size_bytes"]
        try:
            assert_file_identity(
                backup_collection_binding.resolve_backup_object(backup_member_fields["object"]),
                MediaFileIdentity.decode_file_identity(backup_member_fields["identity"]),
            )
        except (ValueError, OSError):
            missing_file_names.append(backup_member_fields["label"])
    return required_restore_bytes, missing_file_names


def build_backup_impact(
    media_runtime_service: MediaLibraryService, backup_impact_request: BackupImpactRequest
) -> tuple[BackupOperationPlan, BackupImpactResponse]:
    """Use registered generations and current disk identities without reading pixels.

    Args:
        media_runtime_service: Active library and media resolver.
        backup_impact_request: Operation and destination chosen in the browser.
    """
    storage_action_kind = backup_impact_request.storage_action_kind
    backup_version_id = backup_impact_request.backup_version_id
    backup_content_mode = backup_impact_request.backup_content_mode
    if (
        (storage_action_kind == "restore") != (backup_impact_request.selected_restore_directory is not None)
        or (storage_action_kind == "backup") != (backup_content_mode is not None)
        or (storage_action_kind == "backup") != (backup_version_id is None)
    ):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    database_transaction_manager = media_runtime_service.database_transaction_manager
    storage_management_service = media_runtime_service.storage_management_service
    storage_action_blockers = []
    missing_file_names = []
    shared_object_count = 0
    total_storage_bytes = 0
    with database_transaction_manager.open_read_session() as storage_read_session:
        backup_preferences_record = storage_read_session.get(BackupPreferencesRecord, 1)
        if not backup_preferences_record:
            raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
        if has_backup_operation(storage_read_session):
            storage_action_blockers.append("busy")
        backup_collection_key = backup_preferences_record.backup_collection_key
        storage_read_session.expunge(backup_preferences_record)
        candidate_asset_snapshots = []
        backup_objects_by_generation = {}
        if backup_version_id:
            backup_version_record = storage_read_session.get(BackupVersionRecord, backup_version_id)
            if (
                not backup_version_record
                or not backup_version_record.is_backup_verified
                or backup_version_record.backup_collection_key != backup_collection_key
            ):
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            backup_content_mode = backup_version_record.backup_content_mode
            expected_manifest_identity = MediaFileIdentity.decode_file_identity(backup_version_record.backup_manifest_identity)
            if storage_action_kind == "backup_delete":
                for backup_object_record, is_object_shared in list_backup_members(storage_read_session, backup_version_id):
                    if is_object_shared:
                        shared_object_count += 1
                    else:
                        total_storage_bytes += backup_object_record.backup_file_size_bytes
        else:
            candidate_asset_snapshots = list_storage_assets(storage_read_session)
            if not storage_action_blockers and backup_content_mode != "database" and list_storage_occupants(storage_read_session)[0]:
                storage_action_blockers.append("busy")
            if backup_content_mode == "incremental":
                backup_objects_by_generation = list_backup_objects(storage_read_session, backup_collection_key)
                storage_read_session.expunge_all()
    backup_collection_binding = decode_backup_collection_binding(backup_preferences_record, database_transaction_manager.library_instance_id)
    backup_collection_binding.verify_backup_binding()
    backup_operation_plan = BackupOperationPlan(
        backup_collection_binding,
        backup_preferences_record.settings_row_version,
        backup_content_mode,
        storage_action_kind,
        candidate_asset_snapshots,
        backup_version_id,
    )
    destination_root_path = backup_collection_binding.backup_root_path
    destination_directory_identity = backup_collection_binding.backup_directory_identity
    affected_asset_count = len(candidate_asset_snapshots)
    affected_file_count = 0
    if backup_version_id:
        backup_manifest_fields = backup_collection_binding.read_backup_manifest(backup_version_id, expected_manifest_identity)
        backup_operation_plan.backup_manifest_fields = backup_manifest_fields
        affected_asset_count = backup_manifest_fields["asset_count"]
        affected_file_count = backup_manifest_fields["file_count"]
        if storage_action_kind == "restore":
            destination_root_path, destination_directory_identity = storage_management_service.verify_directory_selection(
                backup_impact_request.selected_restore_directory, "restore"
            )
            protected_storage_roots = (
                backup_collection_binding.backup_root_path,
                *storage_management_service.list_registered_location_roots(),
            )
            validate_storage_location_separation(destination_root_path, protected_storage_roots)
            if any(destination_root_path.iterdir()):
                storage_action_blockers.append("not_empty")
            backup_operation_plan.restore_directory_path = destination_root_path
            backup_operation_plan.restore_directory_identity = destination_directory_identity
            total_storage_bytes, missing_file_names = inspect_restore_objects(backup_collection_binding, backup_manifest_fields)
    else:
        for storage_asset_record in candidate_asset_snapshots:
            affected_file_count += len(storage_asset_record.asset_member_records)
            if backup_content_mode == "database":
                continue
            try:
                source_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(
                    storage_asset_record.storage_location_id
                )
                source_asset_path = source_media_paths.resolve_asset_directory(
                    storage_asset_record.asset_media_type, storage_asset_record.media_asset_name
                )
            except (ValueError, OSError, AstroPhotoError):
                missing_file_names.append(storage_asset_record.media_asset_name)
                continue
            for storage_member_record in storage_asset_record.asset_member_records:
                try:
                    if storage_member_record.is_file_missing:
                        raise FileNotFoundError
                    assert_file_identity(
                        source_asset_path / storage_member_record.stored_file_name,
                        MediaFileIdentity.decode_file_identity(storage_member_record.file_identity_fields),
                    )
                except (OSError, ValueError):
                    missing_file_names.append(storage_asset_record.media_asset_name + "/" + storage_member_record.stored_file_name)
                    continue
                backup_object_record = backup_objects_by_generation.get(
                    (storage_member_record.managed_file_id, storage_member_record.file_generation_number)
                )
                if backup_object_record:
                    try:
                        assert_file_identity(
                            backup_collection_binding.resolve_backup_object(backup_object_record.backup_object_name),
                            MediaFileIdentity.decode_file_identity(backup_object_record.backup_object_identity),
                        )
                    except (ValueError, OSError):
                        pass
                    else:
                        backup_operation_plan.backup_objects_by_file_id[storage_member_record.managed_file_id] = {
                            "id": backup_object_record.backup_object_id,
                            "object": backup_object_record.backup_object_name,
                            "identity": backup_object_record.backup_object_identity,
                        }
                        shared_object_count += 1
                        continue
                total_storage_bytes += storage_member_record.file_size_bytes
        if backup_content_mode == "incremental" and not shared_object_count:
            backup_operation_plan.backup_content_mode = "full"
    if storage_action_kind != "backup_delete":
        backup_operation_plan.storage_volume_id, available_write_bytes = measure_backup_capacity(
            storage_management_service, destination_root_path, destination_directory_identity
        )
        if total_storage_bytes > available_write_bytes:
            storage_action_blockers.append("capacity")
    if missing_file_names:
        storage_action_blockers.append("missing")
    backup_operation_plan.confirmation_scope_fields = (
        storage_action_kind,
        backup_version_id,
        backup_operation_plan.backup_content_mode,
        backup_collection_key,
        backup_operation_plan.settings_row_version,
        str(destination_root_path),
        destination_directory_identity.encode_directory_identity(),
        [
            (
                storage_asset_record.media_asset_id,
                storage_asset_record.asset_row_version,
                [
                    (storage_member_record.managed_file_id, storage_member_record.file_generation_number)
                    for storage_member_record in storage_asset_record.asset_member_records
                ],
            )
            for storage_asset_record in candidate_asset_snapshots
        ],
        sorted(backup_operation_plan.backup_objects_by_file_id),
        total_storage_bytes,
        shared_object_count,
    )
    return backup_operation_plan, BackupImpactResponse(
        mode=backup_operation_plan.backup_content_mode,
        asset_count=affected_asset_count,
        file_count=affected_file_count,
        shared_count=shared_object_count,
        total_bytes=total_storage_bytes,
        missing=missing_file_names,
        blockers=storage_action_blockers,
        confirmation=None
        if storage_action_blockers
        else storage_management_service.storage_token_manager.create_confirmation_token(
            "backup", backup_operation_plan.confirmation_scope_fields
        ),
    )
