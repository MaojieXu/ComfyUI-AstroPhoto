"""Exports verification for managed media."""

from __future__ import annotations

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....database.repositories.media_operations import get_media_operation, update_media_operation, update_media_operation_item
from ....domain.operations import OperationCallerScope
from ....schemas.media import AcceptedOperation, ExportVerifyInput
from ....storage.media import MediaFileIdentity
from ....storage.media import reading as media_reading
from ..exports.export import _assert_export_target, _get_export_target
from ..operations import _all_items, _finish_management_operation
from ..recovery.snapshots import _operation_item_snapshot
from ..runner import OperationControl, OperationQueueFull, OperationRunnerStopped
from ..runtime import MediaRuntime


def verify_export(
    runtime: MediaRuntime,
    operation_id: int,
    data: ExportVerifyInput,
    *,
    caller_scope: OperationCallerScope = "workbench",
) -> AcceptedOperation:
    target = _get_export_target(runtime, data.destination, caller_scope)
    with runtime.database.open_write_transaction() as tx:
        operation = get_media_operation(tx.database_write_session, operation_id)
        if operation is None or operation.media_operation_kind != "export" or operation.media_operation_caller_scope != caller_scope:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if operation.media_operation_status == "completed":
            return AcceptedOperation(operation_id=operation.media_operation_id, kind="export", status="completed")
        if operation.media_operation_status in ("queued", "running"):
            if operation.media_operation_phase == "verifying":
                return AcceptedOperation(operation_id=operation.media_operation_id, kind="export", status=operation.media_operation_status)
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "export_still_running"})
        if operation.media_operation_status != "unconfirmed":
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "export_not_verifiable"})
        update_media_operation(
            tx.database_write_session,
            operation_id,
            {"status": "queued", "phase": "verifying", "cancel_requested": False, "error": None},
        )
    with runtime._plans_lock:
        runtime._export_jobs[operation_id] = target
    try:
        runtime.runner.submit(
            operation_id,
            lambda control: _run_export_verification(runtime, operation_id, caller_scope, control),
        )
    except (OperationQueueFull, OperationRunnerStopped, ValueError):
        with runtime._plans_lock:
            runtime._export_jobs.pop(operation_id, None)
        _finish_management_operation(
            runtime,
            operation_id,
            status="unconfirmed",
            result=None,
            error={
                "code": "export_verification_unavailable",
                "stage": "verification_queue",
                "reason_code": "verification_queue_unavailable",
                "request_id": None,
            },
        )
        return AcceptedOperation(operation_id=operation_id, kind="export", status="unconfirmed")
    else:
        with runtime._plans_lock:
            runtime._export_targets.pop(data.destination, None)
    return AcceptedOperation(operation_id=operation_id, kind="export", status="queued")


def _run_export_verification(
    runtime: MediaRuntime,
    operation_id: int,
    caller_scope: OperationCallerScope,
    control: OperationControl,
) -> None:
    try:
        with runtime.runner.acquire_storage() as binding:
            if binding.library_instance_identifier != runtime.database.library_instance_id:
                _finish_management_operation(
                    runtime,
                    operation_id,
                    status="unconfirmed",
                    result=None,
                    error={
                        "code": "export_verification_unavailable",
                        "stage": "verification",
                        "reason_code": "storage_instance_changed",
                        "request_id": None,
                    },
                )
                return
            with runtime.database.open_write_transaction() as tx:
                update_media_operation(tx.database_write_session, operation_id, {"status": "running", "phase": "verifying"})
            with runtime.database.open_read_session() as session:
                operation = get_media_operation(session, operation_id)
                if (
                    operation is None
                    or operation.media_operation_kind != "export"
                    or operation.media_operation_caller_scope != caller_scope
                ):
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                items = [_operation_item_snapshot(item) for item in _all_items(runtime, session, operation_id)]
                receipt = dict(operation.media_operation_receipt or {})
                asset_name = receipt.get("output_name")
                target_asset_id = operation.target_asset_id
                expected_count = operation.total_item_count
                with runtime._plans_lock:
                    target = runtime._export_jobs.get(operation_id)
            if target is None or target.caller_scope != caller_scope:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            expected_entries: dict[str, MediaFileIdentity] = {}
            for item in items:
                # Publication renames the staged directory. Only the copied files' identities survive that move.
                output = item.result or {}
                name = output.get("output_name")
                identity = output.get("output_identity")
                if (
                    item.stage != "committed"
                    or not isinstance(name, str)
                    or name != (item.intent or {}).get("stored_filename")
                    or not isinstance(identity, dict)
                    or output.get("size_bytes") != identity.get("size_bytes")
                ):
                    break
                expected_entries[name] = MediaFileIdentity.decode_file_identity(identity)
            if (
                not isinstance(asset_name, str)
                or not expected_count
                or len(items) != expected_count
                or len(expected_entries) != expected_count
            ):
                _finish_management_operation(
                    runtime,
                    operation_id,
                    status="unconfirmed",
                    result=None,
                    error={
                        "code": "export_manifest_unavailable",
                        "stage": "verification",
                        "reason_code": "operation_manifest_incomplete",
                        "request_id": None,
                    },
                )
                return
            if control.stopping:
                _finish_management_operation(
                    runtime,
                    operation_id,
                    status="unconfirmed",
                    result=None,
                    error={
                        "code": "export_verification_cancelled",
                        "stage": "verification",
                        "reason_code": "verification_cancelled",
                        "request_id": None,
                    },
                )
                return
            _assert_export_target(runtime, target)
            verified_bytes = media_reading.verify_export_directory(runtime.files, target.directory, asset_name, expected_entries)
            _assert_export_target(runtime, target)
            if control.stopping:
                _finish_management_operation(
                    runtime,
                    operation_id,
                    status="unconfirmed",
                    result=None,
                    error={
                        "code": "export_verification_cancelled",
                        "stage": "verification",
                        "reason_code": "verification_cancelled",
                        "request_id": None,
                    },
                )
                return
            if verified_bytes is None:
                _finish_management_operation(
                    runtime,
                    operation_id,
                    status="unconfirmed",
                    result=None,
                    error={
                        "code": "export_output_not_verified",
                        "stage": "verification",
                        "reason_code": "export_manifest_mismatch",
                        "request_id": None,
                    },
                )
                return
            result = {
                "asset_id": target_asset_id or int(receipt.get("asset_id", 0)),
                "file_count": len(expected_entries),
                "copied_count": len(expected_entries),
                "verified_bytes": verified_bytes,
                "output_name": asset_name,
            }
            with runtime.database.open_write_transaction() as tx:
                current = get_media_operation(tx.database_write_session, operation_id)
                if current is None or current.media_operation_status != "running" or current.media_operation_phase != "verifying":
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "export_verification_state_changed"})
                for item in items:
                    item_result = {**(item.result or {}), "verified_after_restart": True}
                    update_media_operation_item(
                        tx.database_write_session, operation_id, item.item_index, {"stage": "committed", "result": item_result}
                    )
                update_media_operation(
                    tx.database_write_session,
                    operation_id,
                    {
                        "status": "completed",
                        "phase": "finished",
                        "processed": len(items),
                        "receipt": {**(current.media_operation_receipt or {}), **result},
                        "cleanup_pending": False,
                        "error": None,
                    },
                )
    except AstroPhotoError as exc:
        _finish_management_operation(
            runtime,
            operation_id,
            status="unconfirmed",
            result=None,
            error={
                "code": exc.code.value,
                "stage": "verification",
                "reason_code": str((exc.details or {}).get("reason", "export_verification_failed")),
                "request_id": None,
            },
        )
    except Exception as exc:
        _finish_management_operation(
            runtime,
            operation_id,
            status="unconfirmed",
            result=None,
            error={
                "code": "export_verification_failed",
                "stage": "verification",
                "reason_code": type(exc).__name__,
                "request_id": None,
            },
        )
    finally:
        with runtime._plans_lock:
            runtime._export_jobs.pop(operation_id, None)
