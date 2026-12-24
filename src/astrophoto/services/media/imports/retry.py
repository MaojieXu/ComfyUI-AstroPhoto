"""Imports retry for managed media."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from itertools import chain

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.repositories.media_operations import get_media_operation, update_media_operation, update_media_operation_item
from ....domain.operations import OperationCallerScope
from ....schemas.media import AcceptedOperation, RetryImportInput
from ....storage.media.reading import read_source_fingerprint
from ..imports.commit import _image_stage_keys, _run_import
from ..imports.models import _Entry, _Plan, _with_consumed
from ..imports.preview import _get_plan, check_settings
from ..operations import _can_retry_import, _fingerprint_json, _import_units, _queue_blocked, _retryable_units
from ..runner import OperationQueueFull, OperationRunnerStopped
from ..runtime import MediaRuntime


def retry_import(
    runtime: MediaRuntime,
    operation_id: int,
    data: RetryImportInput,
    *,
    caller_scope: OperationCallerScope,
) -> AcceptedOperation:
    with runtime._plans_lock:
        return _admit_retry(runtime, operation_id, data, caller_scope)


def _retry_source_plan(runtime: MediaRuntime, preview_id: str | None) -> _Plan:
    if not preview_id:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_source_reselection_required"})
    try:
        return _get_plan(runtime, preview_id)
    except AstroPhotoError as exc:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_source_reselection_required"}) from exc


def _check_current_source(entry: _Entry) -> None:
    try:
        current = read_source_fingerprint(entry.path)
    except (OSError, ValueError) as exc:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_source_reselection_required"}) from exc
    if current != entry.fingerprint:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_source_reselection_required"})


def _admit_retry(runtime: MediaRuntime, operation_id: int, data: RetryImportInput, caller_scope: OperationCallerScope) -> AcceptedOperation:
    retry_digest = hashlib.sha256(
        json.dumps(
            {"unit_indices": sorted(data.unit_indices), "preview_id": data.preview_id},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    with runtime.database.open_read_session() as session:
        operation = get_media_operation(session, operation_id)
        if operation is None or operation.media_operation_kind != "import" or operation.media_operation_caller_scope != caller_scope:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        original_preview = operation.media_operation_preview_id
        previous = (operation.media_operation_retry_receipts or {}).get(data.idempotency_key)
        if previous:
            if previous.get("digest") != retry_digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
            if not _queue_blocked(operation) or (operation.media_operation_receipt or {}).get("pending_retry") != data.idempotency_key:
                return AcceptedOperation(operation_id=operation.media_operation_id, kind="import", status=operation.media_operation_status)
        if ((operation.media_operation_receipt or {}).get("request_metadata") or {}).get("project_target") is not None:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "project_target_retired"})
        if not _can_retry_import(operation):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "units_not_retryable"})
        by_unit = _import_units(session, operation_id, data.unit_indices)
        if not set(data.unit_indices).issubset(_retryable_units(operation, by_unit)):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "units_not_retryable"})
        retry_rows = {
            unit: [(item.operation_item_index, dict(item.media_operation_item_intent or {})) for item in by_unit[unit]]
            for unit in data.unit_indices
        }
        original_equipment_basis = (operation.media_operation_receipt or {}).get("equipment_basis")

    if data.preview_id and len(data.unit_indices) != 1:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_plan_unit_count_mismatch"})
    # A failed reselection keeps its own authorization even when the initial plan expires.
    preview_ids = {unit: data.preview_id or rows[0][1].get("source_preview_id") or original_preview for unit, rows in retry_rows.items()}
    plans = {key: _retry_source_plan(runtime, key) for key in dict.fromkeys(preview_ids.values())}
    base_plan = plans[preview_ids[data.unit_indices[0]]]
    # These sources were pinned only for the original scheduled job. Re-running
    # the node obtains fresh references rather than queuing paths from an old canvas.
    if not data.preview_id and any(
        plan.origin == "workflow" and any(entry.path.is_relative_to(runtime.files.library_storage_root / "cache") for entry in plan.entries)
        for plan in plans.values()
    ):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_source_reselection_required"})
    # Bound previews already carry the operation's original write target, metadata and equipment.
    request_data = base_plan.request
    new_units: dict[int, list[_Entry]] = {}
    settings = runtime.settings
    for preview_id, source_plan in plans.items():
        if source_plan.caller_scope != caller_scope or source_plan.consumed_operation_id not in (None, operation_id):
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if source_plan.consumed_operation_id and data.preview_id and not previous:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "plan_already_consumed"})
        check_settings(source_plan, settings)
        if source_plan.blockers or not source_plan.entries:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "import_plan_not_ready"})
        binding = source_plan.request.retry_for
        if data.preview_id and binding is None:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_plan_binding_required"})
        if binding is not None:
            if binding.operation_id != operation_id or preview_ids.get(binding.unit_index) != preview_id:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "retry_target_changed"})
            new_units[binding.unit_index] = list(source_plan.entries)
        else:
            for entry in source_plan.entries:
                if preview_ids.get(entry.unit_index) == preview_id:
                    new_units.setdefault(entry.unit_index, []).append(entry)
    retry_entries_list: list[_Entry] = []
    for target_unit in sorted(data.unit_indices):
        old_rows = sorted(retry_rows[target_unit], key=lambda row: row[0])
        group = new_units.get(target_unit, [])
        if len(group) != len(old_rows):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_plan_file_count_mismatch"})
        for entry, (old_item_index, intent) in zip(group, old_rows, strict=True):
            if (
                entry.source_asset_id != intent.get("source_asset_id")
                or entry.source_file_id != intent.get("source_file_id")
                or entry.source_row_version != intent.get("source_row_version")
            ):
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_library_source_changed"})
            if not data.preview_id and intent.get("source_fingerprint") != _fingerprint_json(entry.fingerprint):
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_source_reselection_required"})
            _check_current_source(entry)
            retry_entries_list.append(
                replace(
                    entry,
                    source_index=int(intent["source_index"]),
                    item_index=old_item_index,
                    unit_index=target_unit,
                )
            )
    retry_entries = tuple(retry_entries_list)
    retry_plan = replace(base_plan, entries=retry_entries, consumed_operation_id=operation_id)
    stage_keys = _image_stage_keys(runtime, operation_id, retry_plan)
    retry_entries_by_index = {entry.item_index: entry for entry in retry_entries}
    with runtime.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, operation_id)
        if operation is None or operation.media_operation_caller_scope != caller_scope or operation.media_operation_kind != "import":
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        receipts = dict(operation.media_operation_retry_receipts or {})
        previous = receipts.get(data.idempotency_key)
        if previous is not None:
            if previous.get("digest") != retry_digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            if not _queue_blocked(operation) or (operation.media_operation_receipt or {}).get("pending_retry") != data.idempotency_key:
                return AcceptedOperation(operation_id=operation.media_operation_id, kind="import", status=operation.media_operation_status)
        elif operation.media_operation_status in ("queued", "running"):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "operation_retry_in_progress"})
        elif not _can_retry_import(operation):
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "operation_not_retryable"})
        if operation.is_cleanup_pending:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        selected = _import_units(tx.database_write_session, operation_id, data.unit_indices)
        if not set(data.unit_indices).issubset(_retryable_units(operation, selected)):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        for item in chain.from_iterable(selected.values()):
            entry = retry_entries_by_index[item.operation_item_index]
            intent = {
                **({"asset_stage_key": stage_keys[entry.unit_index]} if stage_keys else {}),
                "source_index": entry.source_index,
                "source_preview_id": preview_ids[entry.unit_index],
                "asset_name": entry.asset_name,
                "stored_filename": entry.stored_filename,
                "source_fingerprint": _fingerprint_json(entry.fingerprint),
                "source_asset_id": entry.source_asset_id,
                "source_file_id": entry.source_file_id,
                "source_row_version": entry.source_row_version,
                "media_type": request_data.media_type,
                "equipment_basis": original_equipment_basis,
            }
            intent["upload_key"] = f"runtime/staging/uploads/{entry.upload_id}.upload" if entry.upload_id else None
            update_media_operation_item(
                tx.database_write_session,
                operation_id,
                item.operation_item_index,
                {
                    "stage": "queued",
                    "error": None,
                    "result": None,
                    "intent": intent,
                },
            )
        receipts[data.idempotency_key] = {
            "digest": retry_digest,
            "unit_indices": sorted(data.unit_indices),
            "preview_id": data.preview_id,
            "status": "queued",
        }
        update_media_operation(
            tx.database_write_session,
            operation_id,
            {
                "status": "queued",
                "phase": "queued",
                "cancel_requested": False,
                "error": None,
                "retry_receipts": receipts,
                "receipt": {**(operation.media_operation_receipt or {}), "pending_retry": data.idempotency_key},
            },
        )
    if data.preview_id is not None:
        runtime._plans[data.preview_id] = _with_consumed(base_plan, operation_id)
    try:
        runtime.runner.submit(operation_id, lambda control: _run_import(runtime, operation_id, retry_plan, control, stage_keys))
    except (OperationQueueFull, OperationRunnerStopped, ValueError):
        with runtime.database.open_write_transaction() as tx:
            operation = get_media_operation(tx.database_write_session, operation_id)
            if operation is not None:
                update_media_operation(
                    tx.database_write_session,
                    operation_id,
                    {
                        "status": "blocked",
                        "phase": "finished",
                        "error": {
                            "code": "operation_queue_unavailable",
                            "stage": "queue",
                            "reason_code": "operation_queue_unavailable",
                            "request_id": None,
                        },
                    },
                )
        return AcceptedOperation(operation_id=operation_id, kind="import", status="blocked")
    return AcceptedOperation(operation_id=operation_id, kind="import", status="queued")
