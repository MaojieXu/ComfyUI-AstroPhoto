"""Exports export for managed media."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from ....core.errors.catalog import ApplicationErrorCode
from ....core.errors.exceptions import AstroPhotoError
from ....core.filesystem.operations import rename_without_replacement
from ....core.filesystem.paths import resolve_checked_path, validate_storage_filename
from ....database.models.assets import ManagedFileRecord
from ....database.repositories.assets import get_asset_record
from ....database.repositories.media_operations import (
    MediaOperationInput,
    MediaOperationItemInput,
    create_media_operation,
    find_media_operation,
    get_media_operation,
    update_media_operation,
)
from ....domain.operations import OperationCallerScope, OperationStatus
from ....schemas.media import AcceptedOperation, ExportDestination, ExportDestinationInput, ExportInput
from ....storage.media import MediaFileIdentity
from ....storage.media import identity as media_identity
from ....storage.media import reading as media_reading
from ...assets.occupancy import asset_has_active_operations
from ..manifest import _asset_deletion_state
from ..operations import (
    _all_items,
    _finish_management_operation,
    _mark_cleanup_pending,
    _OperationCancelled,
    _queue_blocked,
    _queue_management_blocked,
    _request_digest,
    _set_item,
    _update_item,
    _update_state,
    _utc,
)
from ..runner import OperationControl, OperationQueueFull, OperationRunnerStopped
from ..runtime import MediaRuntime, _ExportTarget


def export_destination(
    runtime: MediaRuntime,
    data: ExportDestinationInput,
    *,
    caller_scope: OperationCallerScope = "workbench",
) -> ExportDestination:
    directory = resolve_checked_path(Path(data.directory))
    if not directory.is_dir():
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "export_directory_unavailable"})
    root = resolve_checked_path(runtime.files.library_storage_root)
    try:
        directory.relative_to(root)
    except ValueError:
        pass
    else:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "export_into_managed_storage"})
    if not os.access(directory, os.W_OK):
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "export_directory_not_writable"})
    info = directory.lstat()
    token = uuid.uuid4().hex
    expires = datetime.now(UTC) + timedelta(seconds=runtime.settings.export_destination_ttl_seconds)
    with runtime._plans_lock:
        for key, target in list(runtime._export_targets.items()):
            if target.expires_at <= datetime.now(UTC):
                del runtime._export_targets[key]
        runtime._export_targets[token] = _ExportTarget(caller_scope, directory, info.st_dev, info.st_ino, expires)
    return ExportDestination(destination=token, display_name=directory.name, expires_at_utc=_utc(expires))


def export_asset(
    runtime: MediaRuntime,
    asset_id: int,
    data: ExportInput,
    *,
    caller_scope: OperationCallerScope = "workbench",
) -> AcceptedOperation:
    """Export a registered asset while preserving destination ownership and operation receipts."""
    digest = _request_digest(
        {
            "asset_id": asset_id,
            "expected_version": data.expected_version,
            "destination": data.destination,
        }
    )
    with runtime.database.open_read_session() as session:
        existing = find_media_operation(session, "export", caller_scope, data.idempotency_key)
        if existing is not None:
            if existing.media_operation_request_digest != digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            if not _queue_blocked(existing):
                return AcceptedOperation(operation_id=existing.media_operation_id, kind="export", status=existing.media_operation_status)
        asset = get_asset_record(session, asset_id)
        if asset is None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
        if asset.asset_row_version != data.expected_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        state = _asset_deletion_state(runtime, session, asset)
        if state.blockers or state.missing_file_ids or len(state.actual_entries) != state.file_count:
            raise AstroPhotoError(
                ApplicationErrorCode.REVISION_CONFLICT,
                details={
                    "reason": "asset_files_not_exportable",
                    "blockers": list(state.blockers),
                    "missing_file_ids": list(state.missing_file_ids),
                },
            )
        asset_name = asset.media_asset_name
        media_type = asset.asset_media_type
        asset_version = asset.asset_row_version
        expected_rows = []
        for row in state.files:
            assert row.expected is not None  # Invalid registered identities are manifest blockers.
            expected_rows.append((row.file_id, row.position, row.stored_filename, row.expected))
    target = _get_export_target(runtime, data.destination, caller_scope)

    should_schedule = False
    with runtime.database.open_write_transaction() as tx:
        existing = find_media_operation(tx.database_write_session, "export", caller_scope, data.idempotency_key)
        if existing is not None:
            if existing.media_operation_request_digest != digest:
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            if not _queue_blocked(existing):
                return AcceptedOperation(operation_id=existing.media_operation_id, kind="export", status=existing.media_operation_status)
        asset = get_asset_record(tx.database_write_session, asset_id)
        if asset is None or asset.asset_row_version != data.expected_version:
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
        # The worker verifies each original identity again before copying. Keep filesystem checks outside the write transaction.
        current_rows = tx.database_write_session.execute(
            select(
                ManagedFileRecord.managed_file_id,
                ManagedFileRecord.managed_file_position,
                ManagedFileRecord.managed_file_stored_filename,
                ManagedFileRecord.managed_file_registered_fingerprint,
            )
            .where(ManagedFileRecord.media_asset_id == asset_id)
            .order_by(ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id)
        )
        if (
            asset_has_active_operations(tx.database_write_session, asset_id)
            or [
                (fid, position, name, MediaFileIdentity.decode_file_identity(fingerprint))
                for fid, position, name, fingerprint in current_rows
            ]
            != expected_rows
        ):
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "asset_files_changed"})
        if existing is not None:
            operation_id = existing.media_operation_id
            update_media_operation(tx.database_write_session, operation_id, {"status": "queued", "phase": "queued", "error": None})
            should_schedule = True
        else:
            operation = create_media_operation(
                tx.database_write_session,
                MediaOperationInput(
                    media_operation_kind="export",
                    media_operation_caller_scope=caller_scope,
                    media_operation_idempotency_key=data.idempotency_key,
                    media_operation_request_digest=digest,
                    target_asset_id=asset_id,
                    total_item_count=len(expected_rows),
                    media_operation_receipt={
                        "asset_id": asset_id,
                        "file_count": len(expected_rows),
                        "copied_count": 0,
                        "verified_bytes": 0,
                        "output_name": asset_name,
                    },
                ),
                [
                    MediaOperationItemInput(
                        operation_item_index=index,
                        operation_unit_index=0,
                        file_record_id=file_id,
                        operation_stage_name="queued",
                        operation_intent_record={
                            "asset_name": asset_name,
                            "media_type": media_type,
                            "expected_version": asset_version,
                            "stored_filename": stored_filename,
                            "relative_key": runtime.files.build_asset_relative_key(media_type, asset_name, stored_filename),
                            "file_identity": identity.encode_file_identity(),
                        },
                    )
                    for index, (file_id, _position, stored_filename, identity) in enumerate(expected_rows)
                ],
            )
            operation_id = operation.media_operation_id
            operation_receipt = dict(operation.media_operation_receipt or {})
            operation_receipt["output_name"] = _export_directory_name(asset_name, operation_id)
            update_media_operation(tx.database_write_session, operation_id, {"receipt": operation_receipt})
            tx.write_receipt_reference = {"operation_id": operation_id, "resource_id": asset_id}
            should_schedule = True
    if should_schedule:
        with runtime._plans_lock:
            runtime._export_jobs[operation_id] = target
        try:
            runtime.runner.submit(
                operation_id,
                lambda control: _run_export(runtime, operation_id, asset_id, asset_name, caller_scope, control),
            )
        except (OperationQueueFull, OperationRunnerStopped):
            with runtime._plans_lock:
                runtime._export_jobs.pop(operation_id, None)
            _queue_management_blocked(runtime, operation_id, "operation_queue_unavailable")
            return AcceptedOperation(operation_id=operation_id, kind="export", status="blocked")
        else:
            with runtime._plans_lock:
                runtime._export_targets.pop(data.destination, None)
    return AcceptedOperation(operation_id=operation_id, kind="export", status="queued")


def _get_export_target(runtime: MediaRuntime, token: str, caller_scope: OperationCallerScope) -> _ExportTarget:
    with runtime._plans_lock:
        target = runtime._export_targets.get(token)
        if target and target.expires_at <= datetime.now(UTC):
            runtime._export_targets.pop(token, None)
            target = None
    if target is None or target.caller_scope != caller_scope:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND, details={"reason": "export_destination_expired"})
    try:
        directory = resolve_checked_path(target.directory)
        info = directory.lstat()
    except OSError as exc:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "export_directory_unavailable"}) from exc
    if (info.st_dev, info.st_ino) != (target.device, target.inode) or not directory.is_dir() or not os.access(directory, os.W_OK):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "export_destination_changed"})
    root = resolve_checked_path(runtime.files.library_storage_root)
    try:
        directory.relative_to(root)
    except ValueError:
        return target
    raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "export_into_managed_storage"})


def _run_export(
    runtime: MediaRuntime,
    operation_id: int,
    asset_id: int,
    asset_name: str,
    caller_scope: OperationCallerScope,
    control: OperationControl,
) -> None:
    copied = 0
    verified_bytes = 0
    published = False
    export_directory: Path | None = None
    staged_files: dict[str, MediaFileIdentity] = {}
    stage_identity = None
    output_name = asset_name
    try:
        with runtime.runner.acquire_storage() as binding:
            if binding.library_instance_identifier != runtime.database.library_instance_id:
                raise AstroPhotoError(ApplicationErrorCode.STORAGE_NOT_OPEN)
            with runtime._plans_lock:
                target = runtime._export_jobs.get(operation_id)
            if target is None or target.caller_scope != caller_scope:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
            _assert_export_target(runtime, target)
            with runtime.database.open_read_session() as session:
                operation = get_media_operation(session, operation_id)
                asset = get_asset_record(session, asset_id)
                if (
                    operation is None
                    or operation.media_operation_kind != "export"
                    or operation.media_operation_caller_scope != caller_scope
                ):
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                if asset is None or asset.media_asset_name != asset_name:
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                output_name = str((operation.media_operation_receipt or {}).get("output_name", asset_name))
                if operation.is_cancellation_requested:
                    control.cancel_requested.set()
                rows = _all_items(runtime, session, operation_id)
                expected_rows = [
                    (item.operation_item_index, item.managed_file_id, dict(item.media_operation_item_intent or {})) for item in rows
                ]
                if not expected_rows or any(
                    item_id is None or not intent.get("relative_key") or not intent.get("file_identity")
                    for _index, item_id, intent in expected_rows
                ):
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                expected_version = int(expected_rows[0][2].get("expected_version", 0))
                if asset.asset_row_version != expected_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                current_files = list(
                    session.scalars(
                        select(ManagedFileRecord)
                        .where(ManagedFileRecord.media_asset_id == asset_id)
                        .order_by(ManagedFileRecord.managed_file_position, ManagedFileRecord.managed_file_id)
                    )
                )
                expected_ids = [int(file_id) for _index, file_id, _intent in expected_rows]
                if [row.managed_file_id for row in current_files] != expected_ids:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)

            final_directory = resolve_checked_path(target.directory / validate_storage_filename(output_name))
            if final_directory.exists():
                raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "export_name_conflict"})
            export_directory = resolve_checked_path(target.directory / (".astrophoto-export-" + uuid.uuid4().hex))
            try:
                export_directory.mkdir()
            except FileExistsError:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST, details={"reason": "export_name_conflict"}) from None
            stage_identity = media_identity.read_media_directory_identity(export_directory)
            for item_index, _file_id, intent in expected_rows:
                if control.stopping:
                    raise _OperationCancelled
                _assert_export_target(runtime, target)
                if int(intent.get("expected_version", -1)) != expected_version:
                    raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT)
                _update_item(runtime, operation_id, item_index, stage="copying")
                identity = MediaFileIdentity.decode_file_identity(intent["file_identity"])
                copied_file = media_reading.copy_managed_file(
                    runtime.files,
                    str(intent["relative_key"]),
                    export_directory,
                    str(intent["stored_filename"]),
                    identity,
                )
                staged_files[copied_file.export_file_name] = copied_file.exported_file_identity
                with runtime.database.open_write_transaction() as tx:
                    operation = get_media_operation(tx.database_write_session, operation_id)
                    if operation is None:
                        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
                    _set_item(
                        tx.database_write_session,
                        operation_id,
                        item_index,
                        stage="committed",
                        result={
                            "output_name": copied_file.export_file_name,
                            "size_bytes": copied_file.media_size_bytes,
                            "output_identity": copied_file.exported_file_identity.encode_file_identity(),
                        },
                    )
                    receipt = {
                        **(operation.media_operation_receipt or {}),
                        "copied_count": copied + 1,
                        "verified_bytes": verified_bytes + copied_file.media_size_bytes,
                    }
                    update_media_operation(tx.database_write_session, operation_id, {"processed": copied + 1, "receipt": receipt})
                copied += 1
                verified_bytes += copied_file.media_size_bytes
            _assert_export_target(runtime, target)
            media_identity.assert_directory_identity(export_directory, stage_identity)
            media_identity.verify_directory_manifest(export_directory, staged_files)
            if control.stopping:
                raise _OperationCancelled
            rename_without_replacement(export_directory, final_directory)
            published = True
            export_directory = None
            _finish_management_operation(
                runtime,
                operation_id,
                status="completed",
                result={
                    "asset_id": asset_id,
                    "file_count": len(expected_rows),
                    "copied_count": copied,
                    "verified_bytes": verified_bytes,
                    "output_name": output_name,
                },
            )
    except _OperationCancelled:
        _finish_management_operation(
            runtime,
            operation_id,
            status="cancelled",
            result={
                "asset_id": asset_id,
                "file_count": len(expected_rows) if "expected_rows" in locals() else 0,
                "copied_count": copied,
                "verified_bytes": verified_bytes,
                "output_name": output_name,
            },
        )
    except AstroPhotoError as exc:
        if published or exc.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
            return
        status: OperationStatus = "partial" if copied else "failed"
        _finish_management_operation(
            runtime,
            operation_id,
            status=status,
            result={
                "asset_id": asset_id,
                "file_count": len(expected_rows) if "expected_rows" in locals() else 0,
                "copied_count": copied,
                "verified_bytes": verified_bytes,
                "output_name": output_name,
            },
            error={
                "code": exc.code.value,
                "stage": "export",
                "reason_code": str((exc.details or {}).get("reason", "export_failed")),
                "request_id": None,
            },
        )
    except Exception as exc:
        if published:
            # The destination already exists. Only verification may resolve this receipt.
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
            return
        status = "partial" if copied else "failed"
        _finish_management_operation(
            runtime,
            operation_id,
            status=status,
            result={
                "asset_id": asset_id,
                "file_count": len(expected_rows) if "expected_rows" in locals() else 0,
                "copied_count": copied,
                "verified_bytes": verified_bytes,
                "output_name": output_name,
            },
            error={"code": "export_failed", "stage": "export", "reason_code": type(exc).__name__, "request_id": None},
        )
    finally:
        with runtime._plans_lock:
            runtime._export_jobs.pop(operation_id, None)
        if export_directory is not None and stage_identity is not None:
            try:
                media_identity.assert_directory_identity(export_directory, stage_identity)
                media_identity.verify_directory_manifest(export_directory, staged_files)
                for name, identity in staged_files.items():
                    path = export_directory / name
                    media_identity.assert_file_identity(path, identity)
                    path.unlink()
                export_directory.rmdir()
            except (OSError, ValueError):
                _mark_cleanup_pending(runtime, operation_id)


def _assert_export_target(runtime: MediaRuntime, target: _ExportTarget) -> None:
    directory = resolve_checked_path(target.directory)
    info = directory.lstat()
    if (info.st_dev, info.st_ino) != (target.device, target.inode) or not directory.is_dir() or not os.access(directory, os.W_OK):
        raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "export_destination_changed"})


def _export_directory_name(asset_name: str, operation_id: int) -> str:
    suffix = f" ({operation_id})"
    budget = 240 - len(suffix.encode("utf-16-le")) // 2
    prefix: list[str] = []
    used = 0
    for character in asset_name:
        units = len(character.encode("utf-16-le")) // 2
        if used + units > budget:
            break
        prefix.append(character)
        used += units
    safe_prefix = "".join(prefix).rstrip(" .") or "Asset"
    return validate_storage_filename(safe_prefix + suffix)
