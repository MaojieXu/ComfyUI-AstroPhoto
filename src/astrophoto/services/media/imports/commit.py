"""Imports commit for managed media."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path

from ....core.error_catalog import ErrorCode
from ....core.errors import AstroPhotoError
from ....database.repositories.assets import (
    OperationCreate,
    OperationItemCreate,
    add_operation_items,
    create_operation,
    find_operation,
    find_operation_by_preview,
    get_operation,
    update_operation,
    update_operation_item,
)
from ....database.repositories.projects import folder as project_folder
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
    return {entry.unit_index: runtime.files.new_asset_stage_key(operation_id, entry.unit_index) for entry in plan.entries}


def commit(
    runtime: MediaRuntime,
    preview_id: str,
    idempotency_key: str,
    *,
    caller_scope: OperationCallerScope = "workbench",
    on_scheduled: Callable[[Future[None]], None] | None = None,
) -> AcceptedOperation:
    with runtime._plans_lock:
        with runtime.database.read() as session:
            prior = find_operation(session, kind="import", caller_scope=caller_scope, idempotency_key=idempotency_key)
            if prior is not None and prior.preview_id != preview_id:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            prior = prior or find_operation_by_preview(session, caller_scope, preview_id)
            if prior is not None and (not _queue_blocked(prior) or (prior.receipt or {}).get("pending_retry")):
                return AcceptedOperation(operation_id=prior.id, kind="import", status=prior.status)
        plan = _get_plan(runtime, preview_id)
        if plan.caller_scope != caller_scope:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if plan.request.retry_for is not None:
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "retry_plan_requires_retry"})
        if plan.blockers or not plan.entries:
            raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "import_plan_not_ready"})
        check_settings(plan, runtime.settings)
        digest = _plan_digest(plan)
        should_schedule = False
        with runtime.database.write() as tx:
            if (target := plan.request.project_target) is not None:
                project_folder(tx.session, target.project_id, target.folder_id)
            existing = find_operation_by_preview(tx.session, caller_scope, preview_id)
            if existing is not None:
                operation_id = existing.id
                if not _queue_blocked(existing) or (existing.receipt or {}).get("pending_retry"):
                    return AcceptedOperation(operation_id=operation_id, kind="import", status=existing.status)
                update_operation(tx.session, operation_id, {"status": "queued", "phase": "queued", "error": None})
                stage_keys = {
                    index: items[0].intent["asset_stage_key"]
                    for index, items in _import_units(tx.session, operation_id).items()
                    if (items[0].intent or {}).get("asset_stage_key")
                }
                should_schedule = True
            else:
                if plan.consumed_operation_id is not None:
                    raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "plan_already_consumed"})
                operation = create_operation(
                    tx.session,
                    OperationCreate(
                        kind="import",
                        caller_scope=caller_scope,
                        idempotency_key=idempotency_key,
                        request_digest=digest,
                        preview_id=preview_id,
                        target_asset_id=plan.append_target_id,
                        total=len(plan.entries),
                        status="queued",
                        phase="queued",
                        receipt={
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
                stage_keys = _image_stage_keys(runtime, operation.id, plan)
                add_operation_items(
                    tx.session,
                    operation.id,
                    [
                        OperationItemCreate(
                            item_index=entry.item_index,
                            unit_index=entry.unit_index,
                            stage="queued",
                            intent={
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
                tx.reference = {"operation_id": operation.id}
                operation_id = operation.id
                should_schedule = True
        runtime._plans[preview_id] = _with_consumed(plan, operation_id)
    if should_schedule:
        try:
            job = runtime.runner.submit(operation_id, lambda control: _run_import(runtime, operation_id, plan, control, stage_keys))
        except (OperationQueueFull, OperationRunnerStopped):
            with runtime.database.write() as tx:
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
        if on_scheduled:
            on_scheduled(job)
    return AcceptedOperation(operation_id=operation_id, kind="import", status="queued")


def _run_import(runtime: MediaRuntime, operation_id: int, plan: _Plan, control: OperationControl, stage_keys: dict[int, str]) -> None:
    with runtime.runner.acquire_storage() as binding:
        if binding.instance_id != runtime.database.instance_id:
            return
        # A cancellation can commit before the runner registers this job.
        with runtime.database.read() as session:
            operation = get_operation(session, operation_id)
            if operation is None:
                return
            if operation.cancel_requested:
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
                        if isinstance(exc, AstroPhotoError) and exc.code == ErrorCode.WRITE_UNCONFIRMED:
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
                        if exc.code == ErrorCode.WRITE_UNCONFIRMED:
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
    with runtime.database.write() as tx:
        operation = get_operation(tx.session, operation_id)
        if operation is None:
            return
        for entry in entries:
            update_operation_item(
                tx.session,
                operation_id,
                entry.item_index,
                {
                    "stage": "failed",
                    "error": {
                        "code": code,
                        "stage": phase or operation.phase,
                        "reason_code": code,
                        "request_id": request_id,
                        "retryable": True,
                    },
                },
            )


def _finish_operation(runtime: MediaRuntime, operation_id: int, *, status: OperationStatus, phase: OperationPhase) -> None:
    with runtime.database.write() as tx:
        operation = get_operation(tx.session, operation_id)
        if operation is None:
            return
        receipt = dict(operation.receipt or {})
        groups = _import_units(tx.session, operation_id)
        upload_ids: set[str] = set()
        created: list[dict[str, object]] = []
        failed: list[dict[str, object]] = []
        remaining: list[int] = []
        for unit_index, items in sorted(groups.items()):
            for item in items:
                key = (item.intent or {}).get("upload_key")
                if key:
                    upload_ids.add(Path(key).stem)
            succeeded = next((item for item in items if item.result and item.result.get("asset_id")), None)
            failed_item = next((item for item in items if item.error), None)
            if succeeded is not None:
                created.append({"unit_index": unit_index, **(succeeded.result or {})})
            elif failed_item is not None:
                error = failed_item.error or {}
                failed.append(
                    {
                        "unit_index": unit_index,
                        "source_index": (failed_item.intent or {}).get("source_index"),
                        "code": error.get("code", "operation_failed"),
                        "stage": error.get("stage", failed_item.stage),
                        "reason_code": error.get("reason_code", "operation_failed"),
                        "request_id": error.get("request_id"),
                        "retryable": bool(error.get("retryable", False)),
                    }
                )
            else:
                if status == "cancelled" and not operation.cleanup_pending:
                    for item in items:
                        if item.result and "fingerprint" in item.result:
                            item.result = None
                remaining.append(unit_index)
        planned = 0 if receipt.get("append") else len(groups)
        receipt.update({"planned_asset_count": planned, "created": created, "failed": failed, "remaining": remaining})
        receipt["created_count"] = len(created)
        receipt["failed_count"] = len(failed)
        receipt["remaining_count"] = len(remaining)
        if status not in ("cancelled", "unconfirmed"):
            status = "completed" if not remaining and not failed else "partial" if created else "failed" if failed else "blocked"
        update_operation(
            tx.session,
            operation_id,
            {
                "status": status,
                "phase": phase,
                "processed": operation.processed,
                "receipt": receipt,
            },
        )
    if status == "completed":
        _release_operation_uploads(runtime, operation_id, upload_ids)


def _plan_digest(plan: _Plan) -> str:
    values = {
        "preview_id": plan.preview_id,
        "media_type": plan.request.media_type,
        "project_target": plan.request.project_target.model_dump() if plan.request.project_target else None,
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
