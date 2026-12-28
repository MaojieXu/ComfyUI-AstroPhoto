"""Re-encode existing images in managed workers, switching one verified generation at a time."""

from __future__ import annotations

from functools import partial

from sqlalchemy.orm import Session

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, WriteUnconfirmedError
from ...database.connection.transactions import DatabaseChangeScope
from ...database.models import ManagedFileRecord, MediaAssetRecord, MediaOperationItemRecord
from ...database.models.storage_locations import ArchivePolicyRecord
from ...database.repositories.media_operations import MediaOperationItemInput, get_media_operation, update_media_operation_item
from ...database.repositories.storage_assets import StorageAssetSnapshot, StorageMemberSnapshot
from ...schemas.media import AcceptedMediaOperation
from ...schemas.storage_actions import StorageTransferRequest
from ...storage.matrices import is_archive_available
from ...storage.media import MediaFileIdentity, StagedMediaFile, deletions, publication
from ...storage.media.identity import assert_directory_identity, assert_file_identity, delete_owned_file, read_media_directory_identity
from .. import LibraryServiceRegistry
from ..media.operations import _finish_management_operation, _OperationCancelledError, _update_operation_item
from ..media.recovery.snapshots import _load_operation_item_snapshots
from ..media.runtime import MediaLibraryService
from .archival_policy import calculate_archive_idle_cutoff_utc
from .execution import run_budgeted_request
from .impact import StorageActionPlan, build_storage_impact
from .jobs import StorageJobContext, StorageJobResult, classify_storage_failure, lookup_storage_job, submit_storage_job


def submit_image_archive(
    active_library_services: LibraryServiceRegistry,
    transfer_request_fields: StorageTransferRequest,
    *,
    archive_policy_version: int | None = None,
    is_idle_worker_required: bool = False,
    reviewed_archive_plan: StorageActionPlan | None = None,
) -> AcceptedMediaOperation:
    """Share review, occupancy and file publication between manual and automatic archiving.

    Args:
        active_library_services: Current library.
        transfer_request_fields: Idempotent and confirmed selection.
        archive_policy_version: Only automatic attempts require a current policy.
        is_idle_worker_required: Let foreground work take precedence.
        reviewed_archive_plan: Reuse the exact candidate scan of the scheduler.
    """
    if transfer_request_fields.storage_action_kind != "archive":
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    media_runtime_service = active_library_services.library_media_runtime
    submitted_request_fields = transfer_request_fields.model_dump(mode="json", by_alias=True, exclude={"storage_confirmation_token"})
    operation_idempotency_key = transfer_request_fields.operation_idempotency_key
    existing_job_receipt = lookup_storage_job(media_runtime_service, "archive", operation_idempotency_key, submitted_request_fields)
    if existing_job_receipt:
        return existing_job_receipt
    if not is_archive_available():
        raise AstroPhotoError(ApplicationErrorCode.STORAGE_LOCATION_UNAVAILABLE)
    archive_action_plan = reviewed_archive_plan or build_storage_impact(active_library_services, transfer_request_fields)
    archive_action_plan.verify_storage_selection(
        active_library_services.storage_management_service, transfer_request_fields.storage_confirmation_token
    )
    selected_frame_entries = [
        (storage_asset_record, storage_member_record)
        for storage_asset_record in archive_action_plan.selected_asset_snapshots
        for storage_member_record in storage_asset_record.asset_member_records
        if not storage_member_record.is_frame_archived
    ]
    operation_item_inputs = [
        MediaOperationItemInput(
            operation_item_index,
            operation_item_index,
            "queued",
            asset_record_id=storage_asset_record.media_asset_id,
            file_record_id=storage_member_record.managed_file_id,
            operation_intent_record={
                "storage_location_id": storage_asset_record.storage_location_id,
                "generation": storage_member_record.file_generation_number,
                "filename": storage_member_record.stored_file_name,
            },
        )
        for operation_item_index, (storage_asset_record, storage_member_record) in enumerate(selected_frame_entries)
    ]
    return submit_storage_job(
        media_runtime_service,
        "archive",
        operation_idempotency_key,
        submitted_request_fields,
        {"automatic": archive_policy_version is not None, "skipped": archive_action_plan.storage_impact_response.skipped_assets_by_reason},
        operation_item_inputs,
        len(operation_item_inputs),
        partial(_run_image_archive, selected_frame_entries, archive_policy_version, is_idle_worker_required),
        archive_action_plan.check_transfer_admission,
    )


class _ArchiveCandidateChangedError(Exception):
    """Exclude one changed asset without cancelling unrelated automatic candidates."""


def _run_image_archive(
    selected_frame_entries: list[tuple[StorageAssetSnapshot, StorageMemberSnapshot]],
    archive_policy_version: int | None,
    is_idle_worker_required: bool,
    storage_job_context: StorageJobContext,
) -> StorageJobResult:
    """Stop at a recoverable frame boundary and preserve completed progress.

    Args:
        selected_frame_entries: Only not-yet-archived members.
        archive_policy_version: Optional automatic policy.
        is_idle_worker_required: Request idle-only grants from F03.
        storage_job_context: Parent task and shared workers.
    """
    storage_job_context.set_operation_progress("converting")
    archived_frame_count = 0
    released_storage_bytes = 0
    skipped_asset_ids: set[int] = set()
    for operation_item_index, (storage_asset_record, storage_member_record) in enumerate(selected_frame_entries):
        try:
            storage_job_context.check_storage_cancellation()
            if storage_asset_record.media_asset_id in skipped_asset_ids:
                continue
            released_storage_bytes += _archive_single_frame(
                storage_job_context,
                storage_asset_record,
                storage_member_record,
                operation_item_index,
                archive_policy_version,
                is_idle_worker_required,
            )
            archived_frame_count += 1
        except WriteUnconfirmedError:
            raise
        except Exception as archive_failure_error:
            is_frame_committed, is_cleanup_pending = _recover_archive_frame(
                storage_job_context.media_runtime_service, storage_job_context.media_operation_id, operation_item_index
            )
            archived_frame_count += int(is_frame_committed)
            if isinstance(archive_failure_error, _ArchiveCandidateChangedError) and not is_cleanup_pending:
                skipped_asset_ids.add(storage_asset_record.media_asset_id)
                continue
            is_operation_cancelled = isinstance(archive_failure_error, _OperationCancelledError)
            return StorageJobResult(
                {
                    "archived_count": archived_frame_count,
                    "released_bytes": released_storage_bytes,
                    "failed_ids": [] if is_operation_cancelled or is_frame_committed else [storage_member_record.managed_file_id],
                    "failed_files": [] if is_operation_cancelled or is_frame_committed else [storage_member_record.stored_file_name],
                    "remaining_count": len(selected_frame_entries) - archived_frame_count,
                },
                "cancelled" if is_operation_cancelled else "partial" if archived_frame_count else "failed",
                is_cleanup_pending,
                None if is_operation_cancelled else classify_storage_failure(archive_failure_error),
            )
    return StorageJobResult(
        {
            "archived_count": archived_frame_count,
            "remaining_count": len(selected_frame_entries) - archived_frame_count,
            "released_bytes": released_storage_bytes,
        },
        "partial" if skipped_asset_ids else "completed",
    )


def _validate_automatic_archive_eligibility(
    archive_eligibility_session: Session, candidate_asset_snapshot: StorageAssetSnapshot, expected_policy_version: int
) -> None:
    """Reject a changed policy or a newly used asset before an automatic switch.

    Args:
        archive_eligibility_session: Read session at admission or write session at publication.
        candidate_asset_snapshot: Asset selected at the idle cutoff.
        expected_policy_version: Policy version captured during selection.
    """
    archive_policy_record = archive_eligibility_session.get(ArchivePolicyRecord, 1)
    if (
        not archive_policy_record
        or not archive_policy_record.is_auto_archive_enabled
        or archive_policy_record.policy_row_version != expected_policy_version
    ):
        raise _OperationCancelledError
    current_asset_record = archive_eligibility_session.get(MediaAssetRecord, candidate_asset_snapshot.media_asset_id)
    if (
        not current_asset_record
        or current_asset_record.asset_row_version != candidate_asset_snapshot.asset_row_version
        or current_asset_record.storage_location_id != candidate_asset_snapshot.storage_location_id
        or current_asset_record.asset_last_used_at_utc > calculate_archive_idle_cutoff_utc(archive_policy_record.archive_idle_days)
    ):
        raise _ArchiveCandidateChangedError


def _archive_single_frame(
    storage_job_context: StorageJobContext,
    storage_asset_record: StorageAssetSnapshot,
    storage_member_record: StorageMemberSnapshot,
    operation_item_index: int,
    archive_policy_version: int | None,
    is_idle_worker_required: bool,
) -> int:
    """Keep old bytes recoverable until file, row, and operation receipt agree.

    Args:
        storage_job_context: Task and its cancellation signal.
        storage_asset_record: Original position and asset name.
        storage_member_record: Original generation and physical identity.
        operation_item_index: Frame checkpoint.
        archive_policy_version: Original policy for automatic work.
        is_idle_worker_required: Admit only when foreground work is absent.
    """
    media_runtime_service = storage_job_context.media_runtime_service
    media_operation_id = storage_job_context.media_operation_id
    storage_management_service = media_runtime_service.storage_management_service
    storage_location_id = storage_asset_record.storage_location_id
    source_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(storage_location_id)
    target_volume_id = storage_management_service.read_location_settings(storage_location_id).storage_volume_id
    database_transaction_manager = media_runtime_service.database_transaction_manager

    def validate_archive_worker_admission() -> None:
        """Skip newly used assets and invalidated policies after waiting for an idle worker."""
        if archive_policy_version is None:
            return
        with database_transaction_manager.open_read_session() as storage_read_session:
            _validate_automatic_archive_eligibility(storage_read_session, storage_asset_record, archive_policy_version)

    original_relative_key = source_media_paths.build_asset_relative_key(
        storage_asset_record.asset_media_type, storage_asset_record.media_asset_name, storage_member_record.stored_file_name
    )
    original_file_path = source_media_paths.resolve_managed_file_path(original_relative_key)
    original_file_identity = MediaFileIdentity.decode_file_identity(storage_member_record.file_identity_fields)
    original_directory_identity = read_media_directory_identity(original_file_path.parent)
    archive_stage_key = source_media_paths.allocate_operation_stage_key(media_operation_id, operation_item_index)
    original_stage_key = source_media_paths.allocate_operation_stage_key(media_operation_id, operation_item_index)
    archive_stage_path = source_media_paths.resolve_operation_stage_path(archive_stage_key)
    source_media_paths.ensure_media_directory(archive_stage_path.parent)
    stage_directory_identity = read_media_directory_identity(archive_stage_path.parent)
    archive_worker_response = run_budgeted_request(
        storage_management_service,
        target_volume_id,
        storage_job_context.operation_control_state,
        {
            "action": "archive",
            "source": str(original_file_path),
            "destination": str(archive_stage_path),
            "fingerprint": storage_member_record.file_identity_fields,
            "parent": stage_directory_identity.encode_directory_identity(),
            "idle_only": is_idle_worker_required,
            "settings": media_runtime_service.media_runtime_settings.runtime_zarr_settings.model_dump(mode="json", by_alias=True),
        },
        media_runtime_service.media_runtime_settings.import_pixel_budget_bytes,
        storage_location_id=storage_location_id,
        admission_check_callback=validate_archive_worker_admission if archive_policy_version is not None else None,
    )
    archived_file_identity = MediaFileIdentity.decode_file_identity(archive_worker_response["fingerprint"])
    try:
        _update_operation_item(
            media_runtime_service,
            media_operation_id,
            operation_item_index,
            operation_item_stage="verifying",
            operation_item_intent={
                "old": storage_member_record.file_identity_fields,
                "new": archive_worker_response["fingerprint"],
                "original_key": original_relative_key,
                "old_stage": original_stage_key,
                "new_stage": archive_stage_key,
                "directory": original_directory_identity.encode_directory_identity(),
                "parent": stage_directory_identity.encode_directory_identity(),
            },
        )
    except WriteUnconfirmedError:
        raise
    except BaseException:
        delete_owned_file(archive_stage_path, archived_file_identity)
        raise
    with source_media_paths.acquire_asset_files(storage_asset_record.media_asset_id):
        storage_job_context.check_storage_cancellation()
        source_media_paths.verify_location_root()
        assert_directory_identity(original_file_path.parent, original_directory_identity)
        assert_directory_identity(archive_stage_path.parent, stage_directory_identity)
        deletions.stage_file_deletion(
            source_media_paths, original_relative_key, media_operation_id, original_file_identity, requested_stage_key=original_stage_key
        )
        try:
            publication.publish_staged_file(
                source_media_paths,
                StagedMediaFile(archive_stage_key, archived_file_identity),
                asset_media_type=storage_asset_record.asset_media_type,
                media_asset_name=storage_asset_record.media_asset_name,
                stored_media_filename=storage_member_record.stored_file_name,
            )
            with database_transaction_manager.open_write_transaction() as database_write_transaction:
                storage_write_session = database_write_transaction.database_write_session
                archive_operation_record = get_media_operation(storage_write_session, media_operation_id)
                if archive_operation_record.is_cancellation_requested:
                    raise _OperationCancelledError
                if archive_policy_version is not None:
                    _validate_automatic_archive_eligibility(storage_write_session, storage_asset_record, archive_policy_version)
                current_file_record = storage_write_session.get_one(ManagedFileRecord, storage_member_record.managed_file_id)
                if (
                    current_file_record.managed_file_generation != storage_member_record.file_generation_number
                    or current_file_record.managed_file_registered_fingerprint != storage_member_record.file_identity_fields
                ):
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                current_file_record.managed_file_registered_fingerprint = archived_file_identity.encode_file_identity()
                current_file_record.managed_file_size_bytes = archived_file_identity.media_size_bytes
                current_file_record.managed_file_generation += 1
                current_file_record.is_frame_archived = True
                archive_operation_record.processed_item_count += 1
                archive_operation_record.is_cleanup_pending = True
                update_media_operation_item(
                    storage_write_session,
                    media_operation_id,
                    operation_item_index,
                    {"stage": "committed", "result": {"file_id": storage_member_record.managed_file_id}},
                )
                database_write_transaction.register_change_scope(DatabaseChangeScope.LIBRARY)
                database_write_transaction.write_receipt_reference = {"operation_id": media_operation_id}
        except WriteUnconfirmedError:
            raise
        except Exception:
            _recover_archive_frame(media_runtime_service, media_operation_id, operation_item_index)
            raise
    delete_owned_file(source_media_paths.resolve_operation_stage_path(original_stage_key), original_file_identity)
    return max(0, original_file_identity.media_size_bytes - archived_file_identity.media_size_bytes)


def _recover_archive_frame(
    media_runtime_service: MediaLibraryService, media_operation_id: int, operation_item_index: int
) -> tuple[bool, bool]:
    """Reconcile only known identities. Never infer ownership from a matching name.

    Args:
        media_runtime_service: Reopened or current library.
        media_operation_id: Parent task.
        operation_item_index: Affected frame.
    """
    from ...storage.media.identity import MediaDirectoryIdentity, move_owned_file, read_media_file_identity

    with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
        archive_item_record = storage_read_session.get_one(MediaOperationItemRecord, (media_operation_id, operation_item_index))
        is_frame_committed = archive_item_record.media_operation_item_stage == "committed"
        if archive_item_record.media_operation_item_stage in ("queued", "reverted"):
            return False, False
        archive_intent_fields = archive_item_record.media_operation_item_intent
        media_asset_id = archive_item_record.media_asset_id
        current_file_record = storage_read_session.get(ManagedFileRecord, archive_item_record.managed_file_id)
        if (
            not current_file_record
            or current_file_record.managed_file_registered_fingerprint != archive_intent_fields["new" if is_frame_committed else "old"]
        ):
            return is_frame_committed, True
    try:
        source_media_paths = media_runtime_service.managed_media_paths.bind_storage_location(archive_intent_fields["storage_location_id"])
        with source_media_paths.acquire_asset_files(media_asset_id):
            original_file_path = source_media_paths.resolve_managed_file_path(archive_intent_fields["original_key"])
            original_stage_path = source_media_paths.resolve_operation_stage_path(archive_intent_fields["old_stage"])
            archive_stage_path = source_media_paths.resolve_operation_stage_path(archive_intent_fields["new_stage"])
            if original_stage_path.parent.name != str(media_operation_id) or archive_stage_path.parent != original_stage_path.parent:
                raise ValueError("Wrong archive staging scope")
            assert_directory_identity(
                original_file_path.parent, MediaDirectoryIdentity.decode_directory_identity(archive_intent_fields["directory"])
            )
            original_file_identity = MediaFileIdentity.decode_file_identity(archive_intent_fields["old"])
            archived_file_identity = MediaFileIdentity.decode_file_identity(archive_intent_fields["new"])
            if original_stage_path.parent.exists():
                assert_directory_identity(
                    original_stage_path.parent, MediaDirectoryIdentity.decode_directory_identity(archive_intent_fields["parent"])
                )
            if is_frame_committed:
                assert_file_identity(original_file_path, archived_file_identity)
                delete_owned_file(original_stage_path, original_file_identity, is_absence_allowed=True)
            else:
                if original_stage_path.exists():
                    assert_file_identity(original_stage_path, original_file_identity)
                    if original_file_path.exists():
                        if read_media_file_identity(original_file_path, is_single_link_required=True) != archived_file_identity:
                            raise ValueError("Archive target replaced")
                        move_owned_file(original_file_path, archive_stage_path, archived_file_identity)
                    move_owned_file(original_stage_path, original_file_path, original_file_identity)
                assert_file_identity(original_file_path, original_file_identity)
                delete_owned_file(archive_stage_path, archived_file_identity, is_absence_allowed=True)
                _update_operation_item(media_runtime_service, media_operation_id, operation_item_index, operation_item_stage="reverted")
    except (OSError, ValueError, AstroPhotoError):
        return is_frame_committed, True
    return is_frame_committed, False


def recover_archive_operation(media_runtime_service: MediaLibraryService, media_operation_id: int) -> None:
    """Report committed frames even if the application stopped before the final receipt.

    Args:
        media_runtime_service: Reopened catalog.
        media_operation_id: Interrupted archive task.
    """
    with media_runtime_service.database_transaction_manager.open_read_session() as storage_read_session:
        archive_item_snapshots = _load_operation_item_snapshots(media_runtime_service, storage_read_session, media_operation_id)
    archived_frame_count = 0
    pending_member_ids = []
    for archive_item_snapshot in archive_item_snapshots:
        if archive_item_snapshot.operation_item_stage in ("queued", "reverted"):
            continue
        is_frame_committed, is_cleanup_pending = _recover_archive_frame(
            media_runtime_service, media_operation_id, archive_item_snapshot.operation_item_index
        )
        archived_frame_count += int(is_frame_committed)
        if is_cleanup_pending:
            pending_member_ids.append(archive_item_snapshot.managed_file_id)
    remaining_frame_count = len(archive_item_snapshots) - archived_frame_count
    _finish_management_operation(
        media_runtime_service,
        media_operation_id,
        media_operation_status="completed" if not remaining_frame_count and not pending_member_ids else "partial" if archived_frame_count else "blocked",
        operation_result_payload={
            "archived_count": archived_frame_count,
            "pending_ids": pending_member_ids,
            "remaining_count": remaining_frame_count,
        },
        is_cleanup_pending=bool(pending_member_ids),
    )
