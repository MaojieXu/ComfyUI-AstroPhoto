"""Create manual snapshots and publish independent incrementally shared versions."""

from __future__ import annotations

from functools import partial
from uuid import uuid4

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from ...core.filesystem.operations import rename_without_replacement
from ...core.logging import write_fallback_message
from ...database.models import BackupObjectRecord, BackupPreferencesRecord, BackupVersionMemberRecord, BackupVersionRecord
from ...database.models.base import generate_record_timestamp_utc
from ...database.repositories.backup_versions import list_backup_versions
from ...database.repositories.media_operations import MediaOperationItemInput, get_media_operation
from ...database.repositories.storage_assets import list_storage_assets
from ...schemas.backups import BackupConfirmationRequest, BackupRemovalResponse, BackupSubmissionRequest
from ...schemas.media import AcceptedMediaOperation
from ...storage.backups import read_database_digest
from ...storage.media.identity import (
    MediaFileIdentity,
    assert_directory_identity,
    assert_file_identity,
    delete_owned_file,
    read_media_directory_identity,
    read_media_file_identity,
)
from ..media.operations import _OperationCancelledError
from ..media.runtime import MediaLibraryService
from .backup_plan import BackupOperationPlan, build_backup_impact
from .collections import remove_backup_version
from .jobs import StorageJobContext, StorageJobResult, lookup_storage_job, submit_storage_job


def recover_backup_operation(media_runtime_service:MediaLibraryService,media_operation_id:int)->None:
    """Reconcile an interrupted backup or a recorded restore target.

    Args:
        media_runtime_service: Reopened original catalog.
        media_operation_id: Interrupted task identity.
    """
    from ..media.operations import _finish_management_operation
    with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
        current_operation_record=get_media_operation(storage_read_session,media_operation_id)
        storage_operation_kind=current_operation_record.media_operation_kind
        saved_operation_receipt=dict(current_operation_record.media_operation_receipt or {})
        backup_version_record=storage_read_session.get(BackupVersionRecord,media_operation_id) if storage_operation_kind == "backup" else None
        is_backup_committed=bool(backup_version_record and backup_version_record.is_backup_verified)
        recovery_receipt_fields={"verified":is_backup_committed}
        is_cleanup_pending=current_operation_record.is_cleanup_pending
        if is_backup_committed:
            recovery_receipt_fields.update(backup_version_id=media_operation_id,copied_bytes=backup_version_record.copied_storage_bytes)
    if storage_operation_kind == "restore":
        from .recovery import recover_verified_restore

        restore_checkpoint_fields = saved_operation_receipt.get("restore_checkpoint")
        if isinstance(restore_checkpoint_fields, dict):
            try:
                recovery_receipt_fields = recover_verified_restore(restore_checkpoint_fields)
            except Exception as restore_verification_error:
                write_fallback_message(
                    f"stage=recover_restore operation={media_operation_id} exception={type(restore_verification_error).__name__}"
                )
                _finish_management_operation(
                    media_runtime_service, media_operation_id, media_operation_status="unconfirmed",
                    operation_result_payload={"verified": False, "restored_path": restore_checkpoint_fields.get("path")},
                    is_cleanup_pending=False,
                )
                return
            _finish_management_operation(
                media_runtime_service, media_operation_id, media_operation_status="completed",
                operation_result_payload=recovery_receipt_fields, is_cleanup_pending=False,
            )
            return
        _finish_management_operation(
            media_runtime_service, media_operation_id, media_operation_status="blocked",
            operation_result_payload={"verified": False, "restored_path": saved_operation_receipt.get("restore_target_path")},
            is_cleanup_pending=False,
        )
        return
    _finish_management_operation(media_runtime_service,media_operation_id,media_operation_status="completed" if is_backup_committed else "blocked",
        operation_result_payload=recovery_receipt_fields,is_cleanup_pending=is_cleanup_pending)


def _verify_backup_request(
    media_runtime_service: MediaLibraryService,
    backup_confirmation_request: BackupConfirmationRequest,
    storage_action_kind: str,
    backup_version_id: int | None,
) -> BackupOperationPlan:
    """Reject a changed target, method, source population or required space.

    Args:
        media_runtime_service: Library selected in the workbench.
        backup_confirmation_request: Impact fields and review token.
        storage_action_kind: Expected route action.
        backup_version_id: Expected path parameter.
    """
    if (
        storage_action_kind != backup_confirmation_request.storage_action_kind
        or backup_version_id != backup_confirmation_request.backup_version_id
    ):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    backup_operation_plan, backup_impact_response = build_backup_impact(media_runtime_service, backup_confirmation_request)
    if backup_impact_response.storage_action_blockers:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
    media_runtime_service.storage_management_service.storage_token_manager.verify_confirmation_token(
        "backup", backup_operation_plan.confirmation_scope_fields, backup_confirmation_request.storage_confirmation_token
    )
    return backup_operation_plan


def delete_backup_version(
    media_runtime_service: MediaLibraryService, backup_version_id: int, backup_confirmation_request: BackupConfirmationRequest
) -> BackupRemovalResponse:
    """Remove a single version after reviewing its shared references.

    Args:
        media_runtime_service: User library.
        backup_version_id: Selected history entry.
        backup_confirmation_request: Confirmed cleanup scope.
    """
    storage_management_service = media_runtime_service.storage_management_service
    with storage_management_service.storage_catalog_lock:
        backup_operation_plan = _verify_backup_request(
            media_runtime_service, backup_confirmation_request, "backup_delete", backup_version_id
        )
        return remove_backup_version(storage_management_service, backup_operation_plan.backup_collection_binding, backup_version_id)


def submit_backup_operation(
    media_runtime_service: MediaLibraryService, backup_submission_request: BackupSubmissionRequest, backup_version_id: int | None = None
) -> AcceptedMediaOperation:
    """Schedule only user-confirmed work and reuse the original receipt on replay.

    Args:
        media_runtime_service: Current user library.
        backup_submission_request: Confirmed manual action.
        backup_version_id: Present only for restore.
    """
    from .recovery import restore_backup_version

    storage_action_kind = "restore" if backup_version_id else "backup"
    submitted_request_fields = backup_submission_request.model_dump(mode="json", by_alias=True, exclude={"storage_confirmation_token"})
    previous_job_receipt = lookup_storage_job(
        media_runtime_service, storage_action_kind, backup_submission_request.operation_idempotency_key, submitted_request_fields
    )
    if previous_job_receipt:
        return previous_job_receipt
    with media_runtime_service.storage_management_service.storage_catalog_lock:
        backup_operation_plan = _verify_backup_request(
            media_runtime_service, backup_submission_request, storage_action_kind, backup_version_id
        )
        storage_item_inputs = []
        if backup_operation_plan.backup_content_mode != "database":
            storage_item_inputs = [
                MediaOperationItemInput(
                    operation_item_index,
                    operation_item_index,
                    "queued",
                    asset_record_id=storage_asset_record.media_asset_id,
                    operation_intent_record={"storage_location_id": storage_asset_record.storage_location_id},
                )
                for operation_item_index, storage_asset_record in enumerate(backup_operation_plan.candidate_asset_snapshots)
            ]
        total_item_count = (
            len(backup_operation_plan.backup_manifest_fields.get("members", ()))
            if backup_version_id
            else sum(
                len(storage_asset_record.asset_member_records) for storage_asset_record in backup_operation_plan.candidate_asset_snapshots
            )
        )
        return submit_storage_job(
            media_runtime_service,
            storage_action_kind,
            backup_submission_request.operation_idempotency_key,
            submitted_request_fields,
            {
                "mode": backup_operation_plan.backup_content_mode, "backup_version_id": backup_version_id,
                **({"restore_target_path": str(backup_operation_plan.restore_directory_path)} if backup_version_id else {}),
            },
            storage_item_inputs,
            total_item_count if backup_operation_plan.backup_content_mode != "database" else None,
            partial(restore_backup_version if backup_version_id else _create_backup_version, backup_operation_plan),
            backup_operation_plan.check_backup_admission,
        )


def _register_backup_version(
    storage_job_context: StorageJobContext,
    backup_operation_plan: BackupOperationPlan,
    backup_manifest_fields: dict,
    backup_manifest_identity: MediaFileIdentity,
) -> list[int]:
    """Commit the complete reference graph and identify old versions eligible for cleanup.

    Args:
        storage_job_context: Current task.
        backup_operation_plan: Approved settings and reusable objects.
        backup_manifest_fields: Complete immutable published membership.
        backup_manifest_identity: Verified identity of the protected manifest.
    """
    backup_version_id = storage_job_context.media_operation_id
    database_transaction_manager = storage_job_context.media_runtime_service.database_transaction_manager
    with database_transaction_manager.open_write_transaction() as database_write_transaction:
        storage_write_session = database_write_transaction.database_write_session
        backup_preferences_record = storage_write_session.get_one(BackupPreferencesRecord, 1)
        storage_operation_record = get_media_operation(storage_write_session, backup_version_id)
        if storage_operation_record.is_cancellation_requested:
            raise _OperationCancelledError
        if backup_preferences_record.settings_row_version != backup_operation_plan.settings_row_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        backup_collection_key = backup_preferences_record.backup_collection_key
        storage_write_session.add(
            BackupVersionRecord(
                backup_version_id=backup_version_id,
                backup_collection_key=backup_collection_key,
                backup_content_mode=backup_operation_plan.backup_content_mode,
                copied_storage_bytes=backup_manifest_fields["copied_bytes"],
                backup_manifest_identity=backup_manifest_identity.encode_file_identity(),
                created_at_utc=backup_manifest_fields["created_at_utc"],
                is_backup_verified=True,
            )
        )
        version_object_records = {}
        for backup_member_fields in backup_manifest_fields["members"]:
            managed_file_id = backup_member_fields["file_id"]
            if managed_file_id not in backup_operation_plan.backup_objects_by_file_id:
                version_object_records[managed_file_id] = BackupObjectRecord(
                    backup_collection_key=backup_collection_key,
                    backup_object_name=backup_member_fields["object"],
                    managed_file_id=managed_file_id,
                    managed_file_generation=backup_member_fields["generation"],
                    backup_file_size_bytes=backup_member_fields["identity"]["size_bytes"],
                    backup_object_identity=backup_member_fields["identity"],
                )
        storage_write_session.add_all(version_object_records.values())
        storage_write_session.flush()
        storage_write_session.add_all(
            BackupVersionMemberRecord(
                backup_version_id=backup_version_id,
                managed_file_id=backup_member_fields["file_id"],
                backup_object_id=version_object_records[backup_member_fields["file_id"]].backup_object_id
                if backup_member_fields["file_id"] in version_object_records
                else backup_operation_plan.backup_objects_by_file_id[backup_member_fields["file_id"]]["id"],
            )
            for backup_member_fields in backup_manifest_fields["members"]
        )
        storage_operation_record.media_operation_phase = "committed"
        database_write_transaction.write_receipt_reference = {"operation_id": backup_version_id}
        if not backup_preferences_record.is_automatic_cleanup_enabled:
            return []
        # A long-running job can finish out of id order. Never retire its own newly verified version.
        previous_version_ids = [
            backup_version_record.backup_version_id
            for backup_version_record in list_backup_versions(storage_write_session, backup_collection_key)
            if backup_version_record.backup_version_id != backup_version_id
        ]
        return previous_version_ids[backup_preferences_record.retained_version_count - 1 :]


def _create_backup_version(backup_operation_plan: BackupOperationPlan, storage_job_context: StorageJobContext) -> StorageJobResult:
    """Export the catalog and file list together, then release the snapshot before copying.

    Args:
        backup_operation_plan: Confirmed version plan.
        storage_job_context: Task, cancellation and resource owner.
    """
    media_runtime_service = storage_job_context.media_runtime_service
    database_transaction_manager = media_runtime_service.database_transaction_manager
    backup_collection_binding = backup_operation_plan.backup_collection_binding
    backup_collection_binding.verify_backup_binding()
    backup_version_id = storage_job_context.media_operation_id
    backup_version_path = backup_collection_binding.resolve_backup_version(backup_version_id)
    backup_stage_path = backup_version_path.with_name(".writing-" + uuid4().hex)
    backup_stage_path.mkdir()
    backup_directory_identity = read_media_directory_identity(backup_stage_path)
    backup_archive_path = backup_stage_path / "metadata.dump"
    backup_manifest_fields = {
        "source": database_transaction_manager.library_instance_id,
        "id": backup_version_id,
        "key": backup_collection_binding.backup_collection_key,
        "mode": backup_operation_plan.backup_content_mode,
        "created_at_utc": generate_record_timestamp_utc(),
        "members": [],
        "copied_bytes": 0,
        "directory": backup_directory_identity.encode_directory_identity(),
    }
    created_object_entries = []
    volume_capacity_manager = media_runtime_service.storage_management_service.volume_capacity_manager

    def record_database_bytes(requested_write_bytes: int) -> None:
        """Account for actual dump chunks without a database write lock.

        Args:
            requested_write_bytes: New bytes about to be streamed to the backup drive.
        """
        storage_job_context.check_storage_cancellation()
        with volume_capacity_manager.acquire_volume_capacity(
            backup_operation_plan.storage_volume_id, requested_write_bytes
        ) as record_completed_write:
            record_completed_write(requested_write_bytes)
        backup_manifest_fields["copied_bytes"] += requested_write_bytes

    backup_manifest_identity = None
    backup_dump_identity = None
    try:
        with database_transaction_manager.open_read_session() as storage_read_session:
            backup_operation_plan.check_backup_snapshot(storage_read_session)
            snapshot_asset_entries = (
                list_storage_assets(storage_read_session)
                if backup_operation_plan.backup_content_mode == "database"
                else backup_operation_plan.candidate_asset_snapshots
            )
            backup_manifest_fields["asset_count"] = len(snapshot_asset_entries)
            backup_manifest_fields["file_count"] = sum(
                len(storage_asset_record.asset_member_records) for storage_asset_record in snapshot_asset_entries
            )
            database_transaction_manager.export_database_snapshot(storage_read_session, backup_archive_path, record_database_bytes)
        backup_dump_identity = read_media_file_identity(backup_archive_path, is_single_link_required=True)
        backup_manifest_fields["dump"] = backup_dump_identity.encode_file_identity()
        backup_manifest_fields["digest"] = read_database_digest(backup_archive_path)
        if backup_operation_plan.backup_content_mode != "database":
            _copy_backup_members(backup_operation_plan, storage_job_context, backup_manifest_fields, created_object_entries)
        storage_job_context.set_operation_progress("verifying", len(backup_manifest_fields["members"]))
        backup_collection_binding.verify_backup_binding()
        assert_directory_identity(backup_stage_path, backup_directory_identity)
        assert_file_identity(backup_archive_path, backup_dump_identity)
        for backup_member_fields in backup_manifest_fields["members"]:
            assert_file_identity(
                backup_collection_binding.resolve_backup_object(backup_member_fields["object"]),
                MediaFileIdentity.decode_file_identity(backup_member_fields["identity"]),
            )
        backup_manifest_identity = backup_collection_binding.write_backup_manifest(
            backup_stage_path, backup_manifest_fields, record_database_bytes
        )
        storage_job_context.set_operation_progress("publishing")
        rename_without_replacement(backup_stage_path, backup_version_path)
        backup_stage_path = backup_version_path
        backup_collection_binding.read_backup_manifest(backup_version_id, backup_manifest_identity)
        retired_version_ids = _register_backup_version(
            storage_job_context, backup_operation_plan, backup_manifest_fields, backup_manifest_identity
        )
    except WriteUnconfirmedError:
        raise
    except Exception:
        backup_collection_binding.verify_backup_binding()
        assert_directory_identity(backup_stage_path, backup_directory_identity)
        if backup_manifest_identity:
            delete_owned_file(backup_stage_path / "manifest.dpapi", backup_manifest_identity)
        if backup_dump_identity:
            delete_owned_file(backup_stage_path / "metadata.dump", backup_dump_identity)
        for backup_object_path, backup_object_identity in created_object_entries:
            delete_owned_file(backup_object_path, backup_object_identity)
        backup_stage_path.rmdir()
        raise
    is_cleanup_pending = False
    for retired_version_id in retired_version_ids:
        try:
            backup_removal_response = remove_backup_version(
                media_runtime_service.storage_management_service, backup_collection_binding, retired_version_id, is_retention_cleanup=True
            )
            is_cleanup_pending |= backup_removal_response.is_cleanup_pending
        except Exception:
            is_cleanup_pending = True
            break
    return StorageJobResult(
        {"verified": True, "backup_version_id": backup_version_id, "copied_bytes": backup_manifest_fields["copied_bytes"]},
        is_cleanup_pending=is_cleanup_pending,
    )


def _copy_backup_members(
    backup_operation_plan: BackupOperationPlan,
    storage_job_context: StorageJobContext,
    backup_manifest_fields: dict,
    created_object_entries: list,
) -> None:
    """Create copies only for new generations and preserve every member reference.

    Args:
        backup_operation_plan: Confirmed snapshot.
        storage_job_context: Live cancellation and scheduling.
        backup_manifest_fields: Version under construction.
        created_object_entries: Objects owned solely by the unpublished task.
    """
    from .execution import copy_storage_member

    backup_collection_binding = backup_operation_plan.backup_collection_binding
    media_runtime_service = storage_job_context.media_runtime_service
    for storage_asset_record in backup_operation_plan.candidate_asset_snapshots:
        source_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(storage_asset_record.storage_location_id)
        source_asset_path = source_media_paths.resolve_asset_directory(
            storage_asset_record.asset_media_type, storage_asset_record.media_asset_name
        )
        for storage_member_record in storage_asset_record.asset_member_records:
            storage_job_context.check_storage_cancellation()
            if len(backup_manifest_fields["members"]) % 8 == 0:
                storage_job_context.set_operation_progress("copying", len(backup_manifest_fields["members"]))
            backup_member_fields = {
                "file_id": storage_member_record.managed_file_id,
                "generation": storage_member_record.file_generation_number,
                "label": storage_asset_record.media_asset_name + "/" + storage_member_record.stored_file_name,
            }
            source_file_path = source_asset_path / storage_member_record.stored_file_name
            registered_file_identity = MediaFileIdentity.decode_file_identity(storage_member_record.file_identity_fields)
            source_media_paths.verify_location_root()
            reusable_object_fields = backup_operation_plan.backup_objects_by_file_id.get(storage_member_record.managed_file_id)
            if reusable_object_fields:
                assert_file_identity(source_file_path, registered_file_identity)
                backup_member_fields.update(object=reusable_object_fields["object"], identity=reusable_object_fields["identity"])
            else:
                backup_object_name = uuid4().hex + (".zarr" if registered_file_identity.image_part_identities else ".ser")
                backup_object_path = backup_collection_binding.resolve_backup_object(backup_object_name)
                backup_object_identity = copy_storage_member(
                    media_runtime_service,
                    storage_job_context.operation_control_state,
                    source_file_path,
                    backup_object_path,
                    registered_file_identity,
                    backup_collection_binding.object_directory_identity,
                    backup_operation_plan.storage_volume_id,
                )
                created_object_entries.append((backup_object_path, backup_object_identity))
                backup_manifest_fields["copied_bytes"] += backup_object_identity.media_size_bytes
                backup_member_fields.update(object=backup_object_name, identity=backup_object_identity.encode_file_identity())
            backup_manifest_fields["members"].append(backup_member_fields)
