"""Imports uploads for managed media."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.models.media_operations import MediaOperationItemRecord, MediaOperationRecord
from ....database.repositories.media_operations import list_pending_import_items
from ....domain.operations import OperationCallerScope
from ....schemas.media import TemporaryUploadReceipt, UploadedFileSource
from ....storage.media import uploads as media_upload_storage
from ..operations import _check_import_retry_units, _decode_file_identity, _format_utc_timestamp
from ..runtime import MediaLibraryService
from .models import _ImportSourceSnapshot


def begin_media_upload(media_runtime_service: MediaLibraryService, browser_upload_id: str):
    """Create a bounded writer for one browser upload.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        browser_upload_id: Stable upload identifier allocated by the browser.
    """
    return media_upload_storage.create_upload_writer(
        media_runtime_service.managed_media_paths,
        browser_upload_id,
        maximum_upload_bytes=media_runtime_service.media_runtime_settings.max_upload_bytes,
    )


def finish_media_upload(
    media_runtime_service: MediaLibraryService, media_upload_writer, *, operation_caller_scope: OperationCallerScope = "workbench"
) -> TemporaryUploadReceipt:
    # Demo uploads are process-local. Only the published matrix must survive a restart.
    """Persist a finished upload identity, expiry, and caller ownership.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_upload_writer: Open upload writer whose file should be finished and registered.
        operation_caller_scope: Caller scope that owns the preview or operation.
    """
    completed_upload_source = media_upload_writer.finish_upload_file(is_durable_write=not media_runtime_service.is_image_demo_enabled)
    current_utc_time = datetime.now(UTC)
    upload_expiry_time = current_utc_time + timedelta(seconds=media_runtime_service.media_runtime_settings.preview_ttl_seconds)
    with media_runtime_service._media_state_lock:
        media_runtime_service._browser_uploads_by_id[completed_upload_source.browser_upload_id] = (
            upload_expiry_time,
            operation_caller_scope,
            _decode_file_identity(completed_upload_source.uploaded_file_fingerprint),
        )
    return TemporaryUploadReceipt(
        temporary_upload_id=completed_upload_source.browser_upload_id,
        received_size_bytes=completed_upload_source.uploaded_size_bytes,
        expires_at_utc=_format_utc_timestamp(upload_expiry_time),
    )


def _build_upload_sources(
    media_runtime_service: MediaLibraryService,
    upload_source_request: UploadedFileSource,
    operation_caller_scope: OperationCallerScope,
) -> list[_ImportSourceSnapshot]:
    """Resolve live caller-owned uploads into import source snapshots.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        upload_source_request: Validated browser upload source supplied by the caller.
        operation_caller_scope: Caller scope that owns the preview or operation.
    """
    current_utc_time = datetime.now(UTC)
    _release_expired_media_uploads(media_runtime_service, current_utc_time)
    import_source_snapshots = []
    with media_runtime_service._media_state_lock:
        for upload_source_item in upload_source_request.uploaded_file_items:
            stored_upload_entry = media_runtime_service._browser_uploads_by_id.get(upload_source_item.source_upload_id)
            if (
                stored_upload_entry is None
                or stored_upload_entry[1] != operation_caller_scope
                or stored_upload_entry[0] <= current_utc_time
            ):
                raise AstroPhotoError(
                    ApplicationErrorCode.RESOURCE_NOT_FOUND, public_error_details={"reason": "upload_expired_or_unavailable"}
                )
            source_file_path = media_upload_storage.resolve_upload_path(
                media_runtime_service.managed_media_paths, upload_source_item.source_upload_id
            )
            import_source_snapshots.append(
                _ImportSourceSnapshot(
                    source_file_path,
                    upload_source_item.source_display_name,
                    upload_source_item.source_upload_id,
                    source_file_fingerprint=stored_upload_entry[2],
                    is_path_admitted=True,
                )
            )
    return import_source_snapshots


def _load_protected_uploads(media_runtime_service: MediaLibraryService) -> set[str]:
    """Collect upload identifiers still referenced by live plans or pending import units.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
    """
    protected_upload_ids = {
        import_entry_snapshot.browser_upload_id
        for active_import_plan in media_runtime_service._import_plans_by_id.values()
        if active_import_plan.consumed_operation_id is None
        for import_entry_snapshot in active_import_plan.import_entry_snapshots
        if import_entry_snapshot.browser_upload_id
    }
    with media_runtime_service.database_transaction_manager.open_read_session() as database_read_session:
        pending_import_rows = list_pending_import_items(database_read_session)
        pending_imports_by_id: dict[int, tuple[MediaOperationRecord, list[MediaOperationItemRecord]]] = {}
        for media_operation_record, operation_work_item in pending_import_rows:
            grouped_pending_operation = pending_imports_by_id.setdefault(
                media_operation_record.media_operation_id, (media_operation_record, [])
            )
            grouped_pending_operation[1].append(operation_work_item)
        for media_operation_record, operation_work_items in pending_imports_by_id.values():
            if media_operation_record.media_operation_status in ("queued", "running", "unconfirmed"):
                protected_work_items = operation_work_items
            else:
                import_unit_groups_by_index: dict[int, list[MediaOperationItemRecord]] = {}
                for operation_work_item in operation_work_items:
                    import_unit_groups_by_index.setdefault(operation_work_item.operation_unit_index, []).append(operation_work_item)
                retry_eligibility_decision = _check_import_retry_units(
                    media_operation_record,
                    database_read_session=database_read_session,
                    import_unit_groups_by_index=import_unit_groups_by_index,
                )
                retryable_unit_indices = set(retry_eligibility_decision.retryable_unit_indices)
                protected_work_items = [
                    operation_work_item
                    for operation_work_item in operation_work_items
                    if operation_work_item.operation_unit_index in retryable_unit_indices
                ]
            for operation_work_item in protected_work_items:
                upload_mapping_key = (operation_work_item.media_operation_item_intent or {}).get("upload_key")
                if upload_mapping_key:
                    protected_upload_ids.add(Path(upload_mapping_key).stem)
    return protected_upload_ids


def release_unclaimed_uploads(
    media_runtime_service: MediaLibraryService, browser_upload_ids: set[str], *, operation_caller_scope: OperationCallerScope | None = None
) -> None:
    """Release only unclaimed handles. Internal expiry and post-commit cleanup are best effort.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        browser_upload_ids: Set of upload identifiers eligible for cleanup.
        operation_caller_scope: Caller scope that owns the preview or operation.
    """
    if not browser_upload_ids:
        return
    with media_runtime_service._media_state_lock:
        owned_upload_ids = browser_upload_ids.intersection(media_runtime_service._browser_uploads_by_id)
        if operation_caller_scope is not None and any(
            media_runtime_service._browser_uploads_by_id[browser_upload_id][1] != operation_caller_scope
            for browser_upload_id in owned_upload_ids
        ):
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if not owned_upload_ids:
            return
        for browser_upload_id in owned_upload_ids - _load_protected_uploads(media_runtime_service):
            try:
                media_upload_storage.release_uploaded_file(
                    media_runtime_service.managed_media_paths,
                    browser_upload_id,
                    media_runtime_service._browser_uploads_by_id[browser_upload_id][2],
                )
            except (AstroPhotoError, OSError, ValueError):
                if operation_caller_scope is not None:
                    raise
                continue
            media_runtime_service._browser_uploads_by_id.pop(browser_upload_id, None)


def _release_expired_media_uploads(media_runtime_service: MediaLibraryService, current_utc_time: datetime) -> None:
    """Remove expired previews and release unclaimed uploads whose TTL elapsed.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        current_utc_time: UTC instant used for expiry decisions.
    """
    with media_runtime_service._media_state_lock:
        _remove_expired_import_plans(media_runtime_service, current_utc_time)
        expired_import_preview_ids = {
            browser_upload_id
            for browser_upload_id, (upload_expiration_time, _, _) in media_runtime_service._browser_uploads_by_id.items()
            if upload_expiration_time <= current_utc_time
        }
        release_unclaimed_uploads(media_runtime_service, expired_import_preview_ids)


def _remove_expired_import_plans(media_runtime_service: MediaLibraryService, current_utc_time: datetime) -> None:
    """Remove import previews older than the configured TTL.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        current_utc_time: UTC instant used for expiry decisions.
    """
    preview_ttl_seconds = timedelta(seconds=media_runtime_service.media_runtime_settings.preview_ttl_seconds)
    expired_import_preview_ids = [
        import_preview_id
        for import_preview_id, stored_import_plan in media_runtime_service._import_plans_by_id.items()
        if current_utc_time - stored_import_plan.preview_created_at > preview_ttl_seconds
    ]
    for import_preview_id in expired_import_preview_ids:
        media_runtime_service._import_plans_by_id.pop(import_preview_id, None)


def _release_completed_uploads(media_runtime_service: MediaLibraryService, media_operation_id: int, browser_upload_ids: set[str]) -> None:
    """Remove consumed plans and release uploads after complete import success.

    Args:
        media_runtime_service: Runtime service exposing media storage, settings, and database transactions.
        media_operation_id: Identifier of the durable media operation.
        browser_upload_ids: Set of upload identifiers eligible for cleanup.
    """
    with media_runtime_service._media_state_lock:
        for import_preview_id, stored_import_plan in list(media_runtime_service._import_plans_by_id.items()):
            if stored_import_plan.consumed_operation_id == media_operation_id:
                del media_runtime_service._import_plans_by_id[import_preview_id]
    release_unclaimed_uploads(media_runtime_service, browser_upload_ids)
