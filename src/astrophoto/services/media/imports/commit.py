"""Imports commit for managed media."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    add_operation_items,
    create_media_operation,
    find_media_operation,
    find_media_operation_by_preview,
    get_media_operation,
    update_media_operation,
    update_media_operation_item,
)
from ....domain.operations import OperationCallerScope, OperationPhase, OperationStatus
from ....schemas.media import AcceptedOperation
from ..imports.models import _Entry, _Plan, _with_consumed
from ..imports.prepare import conversion_window
from ..imports.preview import _get_plan, check_settings
from ..imports.publish import _BatchRecoveryRequired, _publish_image_batch, _publish_unit
from ..imports.uploads import _release_operation_uploads
from ..operations import _fingerprint_json, _import_units, _OperationCancelled, _queue_blocked
from ..runner import OperationControl, OperationQueueFull, OperationRunnerStopped
from ..runtime import MediaRuntime


def _image_stage_keys(runtime: MediaRuntime, operation_id: int, plan: _Plan) -> dict[int, str]:
    if plan.request.media_type != "image" or plan.append_target_id is not None:
        return {}
    return {entry.unit_index: runtime.files.allocate_asset_stage_key(operation_id, entry.unit_index) for entry in plan.entries}


def commit(
    runtime: MediaRuntime,
    preview_id: str,
    idempotency_key: str,
    *,
    caller_scope: OperationCallerScope = "workbench",
    on_scheduled: Callable[[Future[None]], None] | None = None,
) -> AcceptedOperation:
    with runtime._plans_lock:
        with runtime.database.open_read_session() as session:
            prior = find_media_operation(
                session, media_operation_kind="import", operation_caller_scope=caller_scope, operation_idempotency_key=idempotency_key
            )
            if prior is not None and prior.media_operation_preview_id != preview_id:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            prior = prior or find_media_operation_by_preview(session, caller_scope, preview_id)
            if prior is not None and (not _queue_blocked(prior) or (prior.media_operation_receipt or {}).get("pending_retry")):
                return AcceptedOperation(operation_id=prior.media_operation_id, kind="import", status=prior.media_operation_status)
        plan = _get_plan(runtime, preview_id)
        if plan.caller_scope != caller_scope:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if plan.request.retry_for is not None:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "retry_plan_requires_retry"})
        if plan.blockers or not plan.entries:
            raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "import_plan_not_ready"})
        check_settings(plan, runtime.settings)
        digest = _plan_digest(plan)
        should_schedule = False
        with runtime.database.open_write_transaction() as tx:
            existing = find_media_operation_by_preview(tx.database_write_session, caller_scope, preview_id)
            if existing is not None:
                operation_id = existing.media_operation_id
                if not _queue_blocked(existing) or (existing.media_operation_receipt or {}).get("pending_retry"):
                    return AcceptedOperation(operation_id=operation_id, kind="import", status=existing.media_operation_status)
                update_media_operation(tx.database_write_session, operation_id, {"status": "queued", "phase": "queued", "error": None})
                stage_keys = {
                    index: items[0].media_operation_item_intent["asset_stage_key"]
                    for index, items in _import_units(tx.database_write_session, operation_id).items()
                    if (items[0].media_operation_item_intent or {}).get("asset_stage_key")
                }
                should_schedule = True
            else:
                if plan.consumed_operation_id is not None:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "plan_already_consumed"})
                operation = create_media_operation(
                    tx.database_write_session,
                    MediaOperationInput(
                        media_operation_kind="import",
                        media_operation_caller_scope=caller_scope,
                        media_operation_idempotency_key=idempotency_key,
                        media_operation_request_digest=digest,
                        preview_resource_id=preview_id,
                        target_asset_id=plan.append_target_id,
                        total_item_count=len(plan.entries),
                        media_operation_status="queued",
                        media_operation_phase="queued",
                        media_operation_receipt={
                            "planned_asset_count": 0
                            if plan.append_target_id is not None
                            else len({entry.unit_index for entry in plan.entries}),
                            "append": plan.append_target_id is not None,
                            "request_metadata": plan.request.model_dump(mode="json", by_alias=True, exclude_unset=True, exclude={"source"}),
                            "equipment_basis": plan.equipment_basis.model_dump(mode="json", exclude_unset=True)
                            if plan.equipment_basis
                            else None,
                            "origin": plan.origin,
                            **(
                                {
                                    "append_result": {
                                        "asset_id": plan.append_target_id,
                                        "added_count": None,
                                        "file_count": None,
                                        "row_version": None,
                                    }
                                }
                                if plan.append_target_id is not None
                                else {}
                            ),
                        },
                    ),
                )
                stage_keys = _image_stage_keys(runtime, operation.media_operation_id, plan)
                add_operation_items(
                    tx.database_write_session,
                    operation.media_operation_id,
                    [
                        MediaOperationItemInput(
                            operation_item_index=entry.item_index,
                            operation_unit_index=entry.unit_index,
                            operation_stage_name="queued",
                            operation_intent_record={
                                **({"asset_stage_key": stage_keys[entry.unit_index]} if stage_keys else {}),
                                "source_index": entry.source_index,
                                "asset_name": entry.asset_name,
                                "stored_filename": entry.stored_filename,
                                "media_type": plan.request.media_type,
                                "source_fingerprint": _fingerprint_json(entry.fingerprint),
                                "source_asset_id": entry.source_asset_id,
                                "source_file_id": entry.source_file_id,
                                "source_row_version": entry.source_row_version,
                                "upload_key": f"runtime/staging/uploads/{entry.upload_id}.upload" if entry.upload_id else None,
                                "equipment_basis": plan.equipment_basis.model_dump(mode="json", exclude_unset=True)
                                if plan.equipment_basis
                                else None,
                            },
                        )
                        for entry in plan.entries
                    ],
                )
                tx.write_receipt_reference = {"operation_id": operation.media_operation_id}
                operation_id = operation.media_operation_id
                should_schedule = True
        runtime._plans[preview_id] = _with_consumed(plan, operation_id)
    if should_schedule:
        try:
            job = runtime.runner.submit(operation_id, lambda control: _run_import(runtime, operation_id, plan, control, stage_keys))
        except (OperationQueueFull, OperationRunnerStopped):
            with runtime.database.open_write_transaction() as tx:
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
        if on_scheduled:
            on_scheduled(job)
    return AcceptedOperation(operation_id=operation_id, kind="import", status="queued")


def _run_import(runtime: MediaRuntime, operation_id: int, plan: _Plan, control: OperationControl, stage_keys: dict[int, str]) -> None:
    with runtime.runner.acquire_storage() as binding:
        if binding.library_instance_identifier != runtime.database.library_instance_id:
            return
        # A cancellation can commit before the runner registers this job.
        with runtime.database.open_read_session() as session:
            operation = get_media_operation(session, operation_id)
            if operation is None:
                return
            if operation.is_cancellation_requested:
                control.cancel_requested.set()
        units: dict[int, list[_Entry]] = {}
        for entry in plan.entries:
            units.setdefault(entry.unit_index, []).append(entry)
        created_count = 0
        failed_count = 0
        prefetch = () if plan.request.media_type == "sequence" and plan.append_target_id is None else plan.entries
        with conversion_window(
            runtime,
            prefetch,
            control,
            settings=plan.settings,
        ) as take:
            valid_units = list(units.items())
            if plan.request.media_type == "image" and plan.append_target_id is None:
                batch_size = max(1, runtime.settings.import_checkpoint_files)
                for start in range(0, len(valid_units), batch_size):
                    batch_units = valid_units[start : start + batch_size]
                    if control.stopping:
                        _finish_operation(runtime, operation_id, status="cancelled", phase="finished")
                        return
                    # Keep known item failures even if cancellation interrupts the batch.
                    failures: dict[int, tuple[Exception, OperationPhase]] = {}
                    cancelled = False
                    try:
                        created_count += _publish_image_batch(
                            runtime,
                            operation_id,
                            plan,
                            [members for _unit_index, members in batch_units],
                            control,
                            take,
                            failures,
                            stage_keys,
                        )
                    except _BatchRecoveryRequired:
                        raise
                    except _OperationCancelled:
                        cancelled = True
                    except Exception as exc:
                        if isinstance(exc, AstroPhotoError) and exc.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
                            return
                        for unit_index, members in batch_units:
                            if unit_index not in failures:
                                failed_count += 1
                                _fail_unit(runtime, operation_id, members, exc)
                    for unit_index, (error, phase) in failures.items():
                        failed_count += 1
                        _fail_unit(runtime, operation_id, units[unit_index], error, phase=phase)
                    if cancelled or control.stopping:
                        _finish_operation(runtime, operation_id, status="cancelled", phase="finished")
                        return
            else:
                for _unit_index, members in valid_units:
                    if control.stopping:
                        _finish_operation(runtime, operation_id, status="cancelled", phase="finished")
                        return

                    try:
                        _publish_unit(runtime, operation_id, plan, members, control, take)
                    except _OperationCancelled:
                        _finish_operation(runtime, operation_id, status="cancelled", phase="finished")
                        return
                    except AstroPhotoError as exc:
                        if exc.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
                            return
                        failed_count += 1
                        _fail_unit(runtime, operation_id, members, exc)
                        continue
                    except Exception as exc:
                        failed_count += 1
                        _fail_unit(runtime, operation_id, members, exc)
                        continue
                    created_count += 1
                    if control.stopping:
                        _finish_operation(runtime, operation_id, status="cancelled", phase="finished")
                        return
        status: OperationStatus = "completed" if not failed_count else "partial" if created_count else "failed"
        _finish_operation(runtime, operation_id, status=status, phase="finished")


def _fail_unit(
    runtime: MediaRuntime, operation_id: int, entries: list[_Entry], exc: BaseException, *, phase: OperationPhase | None = None
) -> None:
    code = "insufficient_space" if isinstance(exc, OSError) and getattr(exc, "winerror", None) == 112 else "import_failed"
    request_id = None
    with runtime.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, operation_id)
        if operation is None:
            return
        for entry in entries:
            update_media_operation_item(
                tx.database_write_session,
                operation_id,
                entry.item_index,
                {
                    "stage": "failed",
                    "error": {
                        "code": code,
                        "stage": phase or operation.media_operation_phase,
                        "reason_code": code,
                        "request_id": request_id,
                        "retryable": True,
                    },
                },
            )


def _finish_operation(runtime: MediaRuntime, operation_id: int, *, status: OperationStatus, phase: OperationPhase) -> None:
    with runtime.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, operation_id)
        if operation is None:
            return
        receipt = dict(operation.media_operation_receipt or {})
        groups = _import_units(tx.database_write_session, operation_id)
        upload_ids: set[str] = set()
        created: list[dict[str, object]] = []
        failed: list[dict[str, object]] = []
        remaining: list[int] = []
        for unit_index, items in sorted(groups.items()):
            for item in items:
                key = (item.media_operation_item_intent or {}).get("upload_key")
                if key:
                    upload_ids.add(Path(key).stem)
            succeeded = next((item for item in items if item.operation_item_receipt and item.operation_item_receipt.get("asset_id")), None)
            failed_item = next((item for item in items if item.media_operation_item_error), None)
            if succeeded is not None:
                created.append({"unit_index": unit_index, **(succeeded.operation_item_receipt or {})})
            elif failed_item is not None:
                error = failed_item.media_operation_item_error or {}
                failed.append(
                    {
                        "unit_index": unit_index,
                        "source_index": (failed_item.media_operation_item_intent or {}).get("source_index"),
                        "code": error.get("code", "operation_failed"),
                        "stage": error.get("stage", failed_item.media_operation_item_stage),
                        "reason_code": error.get("reason_code", "operation_failed"),
                        "request_id": error.get("request_id"),
                        "retryable": bool(error.get("retryable", False)),
                    }
                )
            else:
                if status == "cancelled" and not operation.is_cleanup_pending:
                    for item in items:
                        if item.operation_item_receipt and "fingerprint" in item.operation_item_receipt:
                            item.operation_item_receipt = None
                remaining.append(unit_index)
        planned = 0 if receipt.get("append") else len(groups)
        receipt.update({"planned_asset_count": planned, "created": created, "failed": failed, "remaining": remaining})
        receipt["created_count"] = len(created)
        receipt["failed_count"] = len(failed)
        receipt["remaining_count"] = len(remaining)
        if status not in ("cancelled", "unconfirmed"):
            status = "completed" if not remaining and not failed else "partial" if created else "failed" if failed else "blocked"
        update_media_operation(
            tx.database_write_session,
            operation_id,
            {
                "status": status,
                "phase": phase,
                "processed": operation.processed_item_count,
                "receipt": receipt,
            },
        )
    if status == "completed":
        _release_operation_uploads(runtime, operation_id, upload_ids)


def _plan_digest(plan: _Plan) -> str:
    values = {
        "preview_id": plan.preview_id,
        "media_type": plan.request.media_type,
        "entries": [
            {
                "source_index": row.source_index,
                "unit_index": row.unit_index,
                "name": row.name,
                "fingerprint": _fingerprint_json(row.fingerprint),
                "asset_name": row.asset_name,
                "stored_filename": row.stored_filename,
            }
            for row in plan.entries
        ],
    }
    serialized = json.dumps(values, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
