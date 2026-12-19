"""Imports retry for managed media."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace

from ....core.error_catalog import ErrorCode
from ....core.errors import AstroPhotoError
from ....database.models.media_operations import AssetOperationItem
from ....database.repositories.assets import get_operation, list_operation_items, update_operation, update_operation_item
from ....domain.operations import OperationCallerScope
from ....schemas.assets import EquipmentBasis
from ....schemas.media import AcceptedOperation, MediaImportInput, RetryImportInput
from ..imports.commit import _run_import
from ..imports.models import _Entry
from ..imports.preview import _get_plan
from ..operations import _all_items, _fingerprint_json, _queue_blocked, _retryable_units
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


def _admit_retry(runtime: MediaRuntime, operation_id: int, data: RetryImportInput, caller_scope: OperationCallerScope) -> AcceptedOperation:
    retry_digest = hashlib.sha256(
        json.dumps(
            {"unit_indices": sorted(data.unit_indices), "preview_id": data.preview_id},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    with runtime.database.read() as session:
        operation = get_operation(session, operation_id)
        if operation is None or operation.kind != "import" or operation.caller_scope != caller_scope:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        items = _all_items(runtime, session, operation_id)
        by_unit: dict[int, list[AssetOperationItem]] = {}
        for item in items:
            by_unit.setdefault(item.unit_index, []).append(item)
        original_preview = operation.preview_id
        previous = (operation.retry_receipts or {}).get(data.idempotency_key)
        if previous:
            if previous.get("digest") != retry_digest:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
            if not _queue_blocked(operation) or (operation.receipt or {}).get("pending_retry") != data.idempotency_key:
                return AcceptedOperation(operation_id=operation.id, kind="import", status=operation.status)
        retryable = set(_retryable_units(session, operation, runtime.settings.max_plan_items))
        if not set(data.unit_indices).issubset(retryable):
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "units_not_retryable"})
        retry_rows = {unit: [(item.item_index, dict(item.intent or {})) for item in by_unit[unit]] for unit in data.unit_indices}
        receipt_metadata = dict(operation.receipt or {})
        original_request = dict(receipt_metadata.get("request_metadata", {}))
        original_equipment_basis = receipt_metadata.get("equipment_basis")
        original_origin = receipt_metadata.get("origin", "imported")

    preview_id = data.preview_id or original_preview
    if not preview_id:
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "retry_source_reselection_required"})
    try:
        source_plan = _get_plan(runtime, preview_id)
    except AstroPhotoError as exc:
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "retry_source_reselection_required"}) from exc
    if source_plan.caller_scope != caller_scope or source_plan.consumed_operation_id not in (None, operation_id):
        raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
    if source_plan.consumed_operation_id and data.preview_id and not previous:
        raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "plan_already_consumed"})
    if source_plan.blockers or not source_plan.entries or source_plan.origin != original_origin:
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "import_plan_not_ready"})
    # Replacement previews authorize bytes, never a different write or a newer target.
    request_data = MediaImportInput.model_validate({**original_request, "source": source_plan.request.source})
    target = request_data.append_to
    if (
        source_plan.request.media_type != request_data.media_type
        or source_plan.append_target_id != (target.asset_id if target else None)
        or source_plan.append_target_version != (target.expected_version if target else None)
    ):
        raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "retry_target_changed"})
    new_units: dict[int, list[_Entry]] = {}
    for entry in source_plan.entries:
        new_units.setdefault(entry.unit_index, []).append(entry)
    if data.preview_id and len(new_units) != len(data.unit_indices):
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "retry_plan_unit_count_mismatch"})
    retry_entries_list: list[_Entry] = []
    for target_unit, key in zip(sorted(data.unit_indices), sorted(new_units if data.preview_id else data.unit_indices), strict=True):
        old_rows = sorted(retry_rows[target_unit], key=lambda row: row[0])
        group = new_units.get(key, [])
        if len(group) != len(old_rows):
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "retry_plan_file_count_mismatch"})
        for entry, (old_item_index, intent) in zip(group, old_rows, strict=True):
            if (
                entry.asset_name != intent.get("asset_name")
                or entry.stored_filename != intent.get("stored_filename")
                or entry.source_asset_id != intent.get("source_asset_id")
                or entry.source_file_id != intent.get("source_file_id")
                or entry.source_row_version != intent.get("source_row_version")
            ):
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "retry_plan_name_mismatch"})
            digest = intent.get("source_sha256")
            if digest is None and intent.get("source_fingerprint") != _fingerprint_json(entry.fingerprint):
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "retry_source_identity_unverified"})
            retry_entries_list.append(
                replace(
                    entry,
                    source_index=int(intent["source_index"]),
                    item_index=old_item_index,
                    unit_index=target_unit,
                    expected_sha256=digest,
                )
            )
    retry_entries = tuple(retry_entries_list)
    retry_plan = replace(
        source_plan,
        request=request_data,
        entries=retry_entries,
        equipment_basis=EquipmentBasis.model_validate(original_equipment_basis) if original_equipment_basis else None,
        consumed_operation_id=operation_id,
    )
    retry_entries_by_index = {entry.item_index: entry for entry in retry_entries}
    with runtime.database.write() as tx:
        operation = get_operation(tx.session, operation_id)
        if operation is None or operation.caller_scope != caller_scope or operation.kind != "import":
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        receipts = dict(operation.retry_receipts or {})
        previous = receipts.get(data.idempotency_key)
        if previous is not None:
            if previous.get("digest") != retry_digest:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            if operation.status in ("queued", "running") or not _queue_blocked(operation):
                return AcceptedOperation(operation_id=operation.id, kind="import", status=operation.status)
        elif operation.status in ("queued", "running"):
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "operation_retry_in_progress"})
        elif operation.status not in ("failed", "partial", "blocked", "cancelled"):
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "operation_not_retryable"})
        if operation.cleanup_pending or not set(data.unit_indices).issubset(
            _retryable_units(tx.session, operation, runtime.settings.max_plan_items)
        ):
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
        selected_rows = list_operation_items(
            tx.session,
            operation_id,
            unit_indices=data.unit_indices,
            limit=runtime.settings.max_plan_items,
        ).items
        for item in selected_rows:
            entry = retry_entries_by_index[item.item_index]
            intent = {
                k: v
                for k, v in (item.intent or {}).items()
                if k
                in {
                    "source_index",
                    "asset_name",
                    "stored_filename",
                    "source_fingerprint",
                    "source_asset_id",
                    "source_file_id",
                    "source_row_version",
                    "source_sha256",
                    "source_size_bytes",
                    "media_type",
                    "equipment_basis",
                }
            }
            intent["upload_key"] = f"runtime/staging/uploads/{entry.upload_id}.upload" if entry.upload_id else None
            update_operation_item(
                tx.session,
                operation_id,
                item.item_index,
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
        update_operation(
            tx.session,
            operation_id,
            {
                "status": "queued",
                "phase": "queued",
                "cancel_requested": False,
                "error": None,
                "retry_receipts": receipts,
                "receipt": {**(operation.receipt or {}), "pending_retry": data.idempotency_key},
            },
        )
    if data.preview_id is not None:
        runtime._plans[data.preview_id] = retry_plan
    try:
        runtime.runner.submit(operation_id, lambda control: _run_import(runtime, operation_id, retry_plan, control))
    except (OperationQueueFull, OperationRunnerStopped, ValueError):
        with runtime.database.write() as tx:
            operation = get_operation(tx.session, operation_id)
            if operation is not None:
                update_operation(
                    tx.session,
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
