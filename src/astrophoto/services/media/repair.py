"""Repair for managed media."""

from __future__ import annotations

from pathlib import Path

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.filesystem.paths import resolve_checked_path
from ...database.connection.transactions import DatabaseChangeScope
from ...database.models.assets import ManagedFileRecord
from ...database.repositories.assets import get_asset_file, get_asset_record
from ...database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    create_media_operation,
    find_media_operation,
    get_media_operation,
    list_media_operation_items,
    update_media_operation,
    update_media_operation_item,
)
from ...domain.operations import OperationCallerScope
from ...schemas.media import AcceptedOperation, RepairInput, RepairPreview
from ...storage.media import MediaFileIdentity, PublishedMediaFile, StagedMediaFile
from ...storage.media import deletions as media_deletions
from ...storage.media import publication as media_publication
from ...storage.media import reading as media_reading
from ...storage.media import staging as media_staging
from . import decoding
from .imports.models import _Entry
from .imports.prepare import conversion_window, prepare_file
from .manifest import _asset_deletion_scope, _asset_deletion_state, _AssetDeletionState
from .operations import (
    _fingerprint_json,
    _finish_management_operation,
    _mark_cleanup_pending,
    _queue_blocked,
    _queue_management_blocked,
    _request_digest,
    _set_item,
    _update_item,
    _update_state,
)
from .runner import OperationControl, OperationQueueFull, OperationRunnerStopped
from .runtime import MediaRuntime


def _layout(file: ManagedFileRecord | decoding.MediaFacts, *, video: bool) -> dict[str, object]:
    if isinstance(file, decoding.MediaFacts):
        media_layout_fields = {
            "width": file.width,
            "height": file.height,
            "channels": file.channels,
            "sample_type": file.sample_type,
            "bit_depth": file.bit_depth,
        }
        if video:
            media_layout_fields.update(frame_count=file.media_properties.get("frame_count"), pixel_representation=file.pixel_representation)
        return media_layout_fields
    media_layout_fields = {
        "width": file.image_width_pixels,
        "height": file.image_height_pixels,
        "channels": file.image_channel_count,
        "sample_type": file.managed_file_sample_type,
        "bit_depth": file.managed_file_bit_depth,
    }
    if video:
        media_layout_fields.update(
            frame_count=file.managed_file_media_properties.get("frame_count"), pixel_representation=file.managed_file_pixel_representation
        )
    return media_layout_fields


def _validate_layout(expected: dict[str, object], facts: decoding.MediaFacts, *, video: bool, preview: bool = False) -> None:
    actual = _layout(facts, video=video)
    # Container frame counts can be unknown until the last frame is decoded.
    if video and preview and actual["frame_count"] == 0:
        actual["frame_count"] = expected["frame_count"]
    if None in expected.values() or actual != expected:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "repair_source_layout_mismatch"})


def _impact(state: _AssetDeletionState, missing: tuple[int, ...] | None = None) -> str:
    return _request_digest(
        {
            "references": [ref.model_dump() for ref in state.references],
            "missing_file_ids": sorted(state.missing_file_ids if missing is None else missing),
        }
    )


def repair_file(
    runtime: MediaRuntime,
    asset_id: int,
    file_id: int,
    data: RepairInput,
    *,
    caller_scope: OperationCallerScope = "workbench",
) -> RepairPreview | AcceptedOperation:
    source = resolve_checked_path(Path(data.source.paths[0]))
    if not source.is_file():
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "repair_source_unavailable"})
    if source.is_relative_to(resolve_checked_path(runtime.files.library_storage_root)):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "repair_source_inside_storage"})
    source_fingerprint = media_reading.read_source_fingerprint(source)
    digest = _request_digest(
        {
            "asset_id": asset_id,
            "file_id": file_id,
            "expected_version": data.expected_version,
            "source": _fingerprint_json(source_fingerprint),
            "path": str(source),
        }
    )
    with runtime.database.open_read_session() as session:
        if data.confirmation is not None:
            existing = find_media_operation(session, "repair", caller_scope, data.idempotency_key)
            if existing is not None:
                if existing.media_operation_request_digest != digest:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
                if not _queue_blocked(existing):
                    return AcceptedOperation(
                        operation_id=existing.media_operation_id, kind="repair", status=existing.media_operation_status
                    )
        asset = get_asset_record(session, asset_id)
        row = get_asset_file(session, asset_id, file_id)
        if asset is None or row is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if asset.asset_row_version != data.expected_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        state = _asset_deletion_state(runtime, session, asset)
        if state.blockers or file_id not in state.missing_file_ids:
            raise AstroPhotoError(
                ApplicationErrorCode.REVISION_CONFLICT,
                details={"reason": "repair_target_not_missing", "blockers": list(state.blockers)},
            )
        asset_name = asset.media_asset_name
        media_type = asset.asset_media_type
        stored_filename = row.managed_file_stored_filename
        expected = _layout(row, video=media_type == "video")
        file_format = row.managed_file_format

    scope = (caller_scope, digest, data.idempotency_key, _asset_deletion_scope(state))
    if data.confirmation is not None:
        runtime.assets.tokens.verify_confirmation("repair", scope, data.confirmation)
    probe = decoding.probe(source, media_type)
    if not probe.supported or probe.facts is None or probe.internal_format != file_format:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "repair_source_incompatible"})
    _validate_layout(expected, probe.facts, video=media_type == "video", preview=True)
    if media_reading.read_source_fingerprint(source) != source_fingerprint:
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "repair_source_changed"})
    if data.confirmation is None:
        return RepairPreview(
            asset_id=asset_id,
            file_id=file_id,
            expected_version=data.expected_version,
            filename=stored_filename,
            width=expected["width"],
            height=expected["height"],
            channels=expected["channels"],
            bit_depth=expected["bit_depth"],
            sample_type=expected["sample_type"],
            frame_count=expected.get("frame_count"),
            confirmation=runtime.assets.tokens.confirmation("repair", scope),
        )

    with runtime.database.open_write_transaction() as tx:
        existing = find_media_operation(tx.database_write_session, "repair", caller_scope, data.idempotency_key)
        if existing is not None:
            if existing.media_operation_request_digest != digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            if not _queue_blocked(existing):
                return AcceptedOperation(operation_id=existing.media_operation_id, kind="repair", status=existing.media_operation_status)
        asset = get_asset_record(tx.database_write_session, asset_id)
        row = get_asset_file(tx.database_write_session, asset_id, file_id)
        if asset is None or row is None or asset.asset_row_version != data.expected_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        current = _asset_deletion_state(runtime, tx.database_write_session, asset)
        if current != state:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "repair_target_not_missing"})
        operation = (
            existing
            if existing is not None
            else create_media_operation(
                tx.database_write_session,
                MediaOperationInput(
                    media_operation_kind="repair",
                    media_operation_caller_scope=caller_scope,
                    media_operation_idempotency_key=data.idempotency_key,
                    media_operation_request_digest=digest,
                    target_asset_id=asset_id,
                    total_item_count=1,
                    media_operation_receipt={"asset_id": asset_id, "file_id": file_id, "repaired": False, "cleanup_pending": False},
                ),
                [
                    MediaOperationItemInput(
                        operation_item_index=0,
                        operation_unit_index=0,
                        asset_record_id=asset_id,
                        file_record_id=file_id,
                        operation_stage_name="queued",
                        operation_intent_record={
                            "asset_name": asset_name,
                            "media_type": media_type,
                            "stored_filename": row.managed_file_stored_filename,
                            "relative_key": runtime.files.build_asset_relative_key(
                                media_type, asset_name, row.managed_file_stored_filename
                            ),
                            "expected_version": data.expected_version,
                            "layout": expected,
                            "impact": _impact(state),
                            "source_fingerprint": _fingerprint_json(source_fingerprint),
                        },
                    )
                ],
            )
        )
        operation_id = operation.media_operation_id
        if existing is not None:
            update_media_operation(tx.database_write_session, operation_id, {"status": "queued", "phase": "queued", "error": None})
        tx.write_receipt_reference = {"operation_id": operation_id, "resource_id": asset_id, "file_id": file_id}
    runtime._repair_sources[operation_id] = (source, source_fingerprint)
    try:
        runtime.runner.submit(
            operation_id,
            lambda control: _run_repair(runtime, operation_id, asset_id, file_id, caller_scope, probe, control),
        )
    except (OperationQueueFull, OperationRunnerStopped):
        _queue_management_blocked(runtime, operation_id, "operation_queue_unavailable")
        runtime._repair_sources.pop(operation_id, None)
        return AcceptedOperation(operation_id=operation_id, kind="repair", status="blocked")
    return AcceptedOperation(operation_id=operation_id, kind="repair", status="queued")


def _run_repair(
    runtime: MediaRuntime,
    operation_id: int,
    asset_id: int,
    file_id: int,
    caller_scope: OperationCallerScope,
    probe: decoding.ProbeResult,
    control: OperationControl,
) -> None:
    published: PublishedMediaFile | None = None
    staged: StagedMediaFile | None = None
    stage_key: str | None = None
    database_committed = False
    source = runtime._repair_sources.get(operation_id)
    try:
        with runtime.runner.acquire_storage() as binding:
            if binding.library_instance_identifier != runtime.database.library_instance_id:
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_NOT_OPEN)
            if source is None:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "repair_source_reselection_required"})
            source_path, source_fingerprint = source
            with runtime.database.open_read_session() as session:
                operation = get_media_operation(session, operation_id)
                asset = get_asset_record(session, asset_id)
                row = get_asset_file(session, asset_id, file_id)
                if operation is None or operation.media_operation_caller_scope != caller_scope or asset is None or row is None:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                item_page = list_media_operation_items(session, operation_id, maximum_item_count=2)
                item = item_page.page_item_records[0] if item_page.page_item_records else None
                if item is None or not item.media_operation_item_intent:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                expected_version = int(item.media_operation_item_intent["expected_version"])
                expected = item.media_operation_item_intent["layout"]
                impact = item.media_operation_item_intent["impact"]
                asset_name = str(item.media_operation_item_intent["asset_name"])
                media_type = item.media_operation_item_intent["media_type"]
                stored_filename = str(item.media_operation_item_intent["stored_filename"])
                if asset.asset_row_version != expected_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                state = _asset_deletion_state(runtime, session, asset, exclude_operation_id=operation_id)
                if state.blockers or file_id not in state.missing_file_ids or _impact(state) != impact:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "repair_target_not_missing"})
                stage_key = (
                    str(item.media_operation_item_intent["stage_key"]) if item.media_operation_item_intent.get("stage_key") else None
                )

            stage_key = stage_key or runtime.files.allocate_operation_stage_key(operation_id, 0)
            _update_item(runtime, operation_id, 0, stage="staging", intent={"stage_key": stage_key})
            entry = _Entry(0, 0, 0, source_path, source_path.name, None, source_fingerprint, probe, asset_name, stored_filename)
            with conversion_window(runtime, (entry,), control) as take:
                staged, facts, conversion = prepare_file(runtime, entry, stage_key, take, control)
            _validate_layout(expected, facts, video=media_type == "video")
            with runtime.database.open_write_transaction() as tx:
                update_media_operation_item(
                    tx.database_write_session,
                    operation_id,
                    0,
                    {
                        "stage": "staged",
                        "intent": {
                            "media_properties": facts.media_properties,
                            "conversion": conversion,
                            "pixel_representation": facts.pixel_representation,
                            "staged_fingerprint": staged.staged_file_fingerprint,
                        },
                        "result": {
                            "size_bytes": staged.media_size_bytes,
                            "staged_fingerprint": staged.staged_file_fingerprint,
                        },
                    },
                )
                update_media_operation(tx.database_write_session, operation_id, {"phase": "publishing"})
            published = media_publication.publish_staged_file(
                runtime.files,
                staged,
                asset_media_type=media_type,
                media_asset_name=asset_name,
                stored_media_filename=stored_filename,
                should_create_asset_directory=True,
            )
            with runtime.database.open_write_transaction() as tx:
                _set_item(
                    tx.database_write_session,
                    operation_id,
                    0,
                    stage="published",
                    intent={
                        "relative_key": published.published_relative_key,
                        "published_fingerprint": published.published_file_fingerprint,
                    },
                )
                update_media_operation(tx.database_write_session, operation_id, {"phase": "committing"})
            receipt = _commit_repair(
                runtime, operation_id, asset_id, file_id, MediaFileIdentity.decode_file_identity(published.published_file_fingerprint)
            )
            database_committed = True
            _finish_management_operation(runtime, operation_id, status="completed", result=receipt)
    except Exception as exc:
        if isinstance(exc, AstroPhotoError) and exc.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
            return
        if database_committed:
            _mark_cleanup_pending(runtime, operation_id)
            return
        try:
            if published is not None:
                _rollback_published_repair(runtime, operation_id, published)
            elif staged is not None:
                media_staging.remove_staged_file(runtime.files, staged)
        except Exception:
            _mark_cleanup_pending(runtime, operation_id)
        code, reason = "repair_failed", type(exc).__name__
        if isinstance(exc, AstroPhotoError):
            code = exc.code.value
            reason = str((exc.details or {}).get("reason", "repair_failed"))
        elif isinstance(exc, decoding.MediaDecodeError):
            reason = exc.code
        _finish_management_operation(
            runtime,
            operation_id,
            status="failed",
            result=None,
            error={"code": code, "stage": "repair", "reason_code": reason, "request_id": None},
        )
    finally:
        runtime._repair_sources.pop(operation_id, None)


def _commit_repair(runtime: MediaRuntime, operation_id: int, asset_id: int, file_id: int, identity: MediaFileIdentity) -> dict[str, object]:
    with runtime.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, operation_id)
        asset = get_asset_record(tx.database_write_session, asset_id)
        row = get_asset_file(tx.database_write_session, asset_id, file_id)
        page = list_media_operation_items(tx.database_write_session, operation_id, maximum_item_count=2)
        item = page.page_item_records[0] if page.page_item_records else None
        if (
            operation is None
            or asset is None
            or row is None
            or item is None
            or not item.media_operation_item_intent
            or item.managed_file_id != file_id
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        intent = item.media_operation_item_intent
        if (
            asset.asset_row_version != intent["expected_version"]
            or asset.media_asset_name != intent["asset_name"]
            or row.managed_file_stored_filename != intent["stored_filename"]
            or identity.encode_file_identity() != intent["staged_fingerprint"]
            or item.media_operation_item_stage not in ("staged", "published")
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        # Verify the entire directory against the proposed registration in this transaction.
        row.managed_file_registered_fingerprint = identity.encode_file_identity()
        row.managed_file_size_bytes = identity.media_size_bytes
        row.managed_file_media_properties = intent["media_properties"]
        row.managed_file_conversion = intent["conversion"]
        row.managed_file_pixel_representation = intent["pixel_representation"]
        state = _asset_deletion_state(runtime, tx.database_write_session, asset, exclude_operation_id=operation_id)
        missing = (*state.missing_file_ids, file_id)
        if state.blockers or file_id in state.missing_file_ids or _impact(state, missing) != intent["impact"]:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "repair_target_changed"})
        asset.asset_row_version += 1
        receipt = {
            "asset_id": asset_id,
            "file_id": file_id,
            "repaired": True,
            "row_version": asset.asset_row_version,
            "cleanup_pending": False,
            "released_bytes": 0,
        }
        update_media_operation_item(
            tx.database_write_session, operation_id, 0, {"stage": "committed", "asset_id": asset_id, "result": receipt}
        )
        update_media_operation(
            tx.database_write_session, operation_id, {"status": "running", "phase": "cleaning", "processed": 1, "receipt": receipt}
        )
        tx.write_receipt_reference = {"operation_id": operation_id, "resource_id": asset_id, "file_id": file_id}
        tx.register_change_scope(DatabaseChangeScope.LIBRARY)
    return receipt


def _rollback_published_repair(runtime: MediaRuntime, operation_id: int, published: PublishedMediaFile) -> None:
    identity = MediaFileIdentity.decode_file_identity(published.published_file_fingerprint)
    with runtime.database.open_read_session() as session:
        page = list_media_operation_items(session, operation_id, maximum_item_count=2)
        item = page.page_item_records[0] if page.page_item_records else None
        if item is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        cleanup_key = (item.media_operation_item_intent or {}).get("cleanup_stage_key")
    if not isinstance(cleanup_key, str):
        cleanup_key = runtime.files.allocate_operation_stage_key(operation_id, 0)
    _update_item(runtime, operation_id, 0, stage="recovering", intent={"cleanup_stage_key": cleanup_key})
    if media_deletions.has_staged_file(runtime.files, cleanup_key):
        media_deletions.remove_staged_file(runtime.files, cleanup_key, published.published_relative_key, identity)
        return
    deletion = media_deletions.stage_file_deletion(
        runtime.files,
        published.published_relative_key,
        operation_id,
        identity,
        requested_stage_key=cleanup_key,
    )
    media_deletions.remove_staged_file(
        runtime.files, deletion.deletion_stage_key, deletion.original_relative_key, deletion.expected_file_identity
    )
