"""Repair for managed media."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError
from ...core.paths import checked_path
from ...database.models.assets import ManagedFile
from ...database.repositories.assets import (
    OperationCreate,
    OperationItemCreate,
    create_operation,
    find_operation,
    get_asset,
    get_file,
    get_operation,
    list_operation_items,
    update_operation,
    update_operation_item,
)
from ...database.session import ChangeScope
from ...domain.operations import OperationCallerScope
from ...schemas.media import AcceptedOperation, RepairInput
from ...storage.media import FileIdentity, PublishedFile, StagedFile
from ...storage.media import deletions as media_deletions
from ...storage.media import publication as media_publication
from ...storage.media import reading as media_reading
from ...storage.media import staging as media_staging
from .manifest import _asset_deletion_state
from .operations import (
    _finish_management_operation,
    _mark_cleanup_pending,
    _queue_blocked,
    _queue_management_blocked,
    _request_digest,
    _update_item,
    _update_state,
)
from .runner import OperationControl, OperationQueueFull, OperationRunnerStopped
from .runtime import MediaRuntime


def repair_file(
    runtime: MediaRuntime,
    asset_id: int,
    file_id: int,
    data: RepairInput,
    *,
    caller_scope: OperationCallerScope = "workbench",
) -> AcceptedOperation:
    source = checked_path(Path(data.source.paths[0]))
    if not source.is_file():
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "repair_source_unavailable"})
    try:
        source.relative_to(checked_path(runtime.files.layout.root))
    except ValueError:
        pass
    else:
        raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "repair_source_inside_storage"})
    source_fingerprint = media_reading.source_fingerprint(source)
    digest = _request_digest(
        {
            "asset_id": asset_id,
            "file_id": file_id,
            "expected_version": data.expected_version,
            "source": {
                "size_bytes": source_fingerprint.size_bytes,
                "modified_ns": source_fingerprint.modified_ns,
                "device": source_fingerprint.device,
                "inode": source_fingerprint.inode,
            },
        }
    )
    with runtime.database.read() as session:
        existing = find_operation(session, "repair", caller_scope, data.idempotency_key)
        if existing is not None:
            if existing.request_digest != digest:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            if not _queue_blocked(existing):
                return AcceptedOperation(operation_id=existing.id, kind="repair", status=existing.status)
        asset = get_asset(session, asset_id)
        row = get_file(session, asset_id, file_id)
        if asset is None or row is None:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        if asset.row_version != data.expected_version:
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
        state = _asset_deletion_state(runtime, session, asset)
        if state.blockers or file_id not in state.missing_file_ids:
            raise AstroPhotoError(
                ErrorCode.REVISION_CONFLICT,
                details={"reason": "repair_target_not_missing", "blockers": list(state.blockers)},
            )
        expected_hash = row.content_sha256
        expected_size = row.size_bytes
        asset_name = asset.name
        media_type = asset.media_type

    with runtime.database.write() as tx:
        existing = find_operation(tx.session, "repair", caller_scope, data.idempotency_key)
        if existing is not None:
            if existing.request_digest != digest:
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "idempotency_key_conflict"})
            if not _queue_blocked(existing):
                return AcceptedOperation(operation_id=existing.id, kind="repair", status=existing.status)
        asset = get_asset(tx.session, asset_id)
        row = get_file(tx.session, asset_id, file_id)
        if asset is None or row is None or asset.row_version != data.expected_version or row.content_sha256 != expected_hash:
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
        state = _asset_deletion_state(runtime, tx.session, asset)
        if state.blockers or file_id not in state.missing_file_ids:
            raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "repair_target_not_missing"})
        operation = (
            existing
            if existing is not None
            else create_operation(
                tx.session,
                OperationCreate(
                    kind="repair",
                    caller_scope=caller_scope,
                    idempotency_key=data.idempotency_key,
                    request_digest=digest,
                    target_asset_id=asset_id,
                    total=1,
                    receipt={"asset_id": asset_id, "file_id": file_id, "repaired": False, "cleanup_pending": False},
                ),
                [
                    OperationItemCreate(
                        item_index=0,
                        unit_index=0,
                        asset_id=asset_id,
                        file_id=file_id,
                        stage="queued",
                        intent={
                            "asset_name": asset_name,
                            "media_type": media_type,
                            "stored_filename": row.stored_filename,
                            "relative_key": runtime.files.asset_relative_key(media_type, asset_name, row.stored_filename),
                            "expected_version": data.expected_version,
                            "expected_sha256": expected_hash,
                            "expected_size_bytes": expected_size,
                            "missing_file_ids": list(state.missing_file_ids),
                            "source_fingerprint": {
                                "size_bytes": source_fingerprint.size_bytes,
                                "modified_ns": source_fingerprint.modified_ns,
                                "device": source_fingerprint.device,
                                "inode": source_fingerprint.inode,
                            },
                        },
                    )
                ],
            )
        )
        operation_id = operation.id
        if existing is not None:
            update_operation(tx.session, operation_id, {"status": "queued", "phase": "queued", "error": None})
        tx.reference = {"operation_id": operation_id, "resource_id": asset_id, "file_id": file_id}
    runtime._repair_sources[operation_id] = (source, source_fingerprint)
    try:
        runtime.runner.submit(
            operation_id,
            lambda control: _run_repair(runtime, operation_id, asset_id, file_id, caller_scope, control),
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
    _control: OperationControl,
) -> None:
    published: PublishedFile | None = None
    staged: StagedFile | None = None
    stage_key: str | None = None
    database_committed = False
    source = runtime._repair_sources.get(operation_id)
    try:
        with runtime.runner.acquire_storage() as binding:
            if binding.instance_id != runtime.database.instance_id:
                raise AstroPhotoError(ErrorCode.STORAGE_NOT_OPEN)
            if source is None:
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "repair_source_reselection_required"})
            source_path, source_fingerprint = source
            with runtime.database.read() as session:
                operation = get_operation(session, operation_id)
                asset = get_asset(session, asset_id)
                row = get_file(session, asset_id, file_id)
                if operation is None or operation.caller_scope != caller_scope or asset is None or row is None:
                    raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
                item_page = list_operation_items(session, operation_id, limit=2)
                item = item_page.items[0] if item_page.items else None
                if item is None or not item.intent:
                    raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
                expected_version = int(item.intent["expected_version"])
                expected_hash = str(item.intent["expected_sha256"])
                expected_size = int(item.intent["expected_size_bytes"])
                missing_before = set(int(value) for value in item.intent.get("missing_file_ids", []))
                asset_name = str(item.intent["asset_name"])
                media_type = item.intent["media_type"]
                stored_filename = str(item.intent["stored_filename"])
                if asset.row_version != expected_version or row.content_sha256 != expected_hash:
                    raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
                state = _asset_deletion_state(runtime, session, asset, exclude_operation_id=operation_id)
                if state.blockers or file_id not in state.missing_file_ids:
                    raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "repair_target_not_missing"})
                stage_key = str(item.intent["stage_key"]) if item.intent.get("stage_key") else None

            stage_key = stage_key or runtime.files.new_operation_stage_key(operation_id, 0)
            _update_item(runtime, operation_id, 0, stage="staging", intent={"stage_key": stage_key})
            staged = media_staging.stage_copy(
                runtime.files,
                source_path,
                stage_key=stage_key,
                max_bytes=runtime.settings.max_upload_bytes,
            )
            if staged.sha256 != expected_hash or staged.size_bytes != expected_size:
                media_staging.discard_staged(runtime.files, staged)
                staged = None
                raise AstroPhotoError(ErrorCode.INVALID_REQUEST, details={"reason": "repair_source_content_mismatch"})
            if media_reading.source_fingerprint(source_path) != source_fingerprint:
                media_staging.discard_staged(runtime.files, staged)
                staged = None
                raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "repair_source_changed"})
            with runtime.database.write() as tx:
                update_operation_item(
                    tx.session,
                    operation_id,
                    0,
                    {
                        "stage": "staged",
                        "intent": {"staged_fingerprint": staged.fingerprint},
                        "result": {
                            "sha256": staged.sha256,
                            "size_bytes": staged.size_bytes,
                            "staged_fingerprint": staged.fingerprint,
                        },
                    },
                )
                update_operation(tx.session, operation_id, {"phase": "publishing"})
            published = media_publication.publish(
                runtime.files,
                staged,
                media_type=media_type,
                asset_name=asset_name,
                stored_filename=stored_filename,
                create_asset_directory=True,
            )
            _update_item(
                runtime,
                operation_id,
                0,
                stage="published",
                intent={"relative_key": published.relative_key, "published_fingerprint": published.fingerprint},
            )
            with runtime.database.write() as tx:
                update_operation(tx.session, operation_id, {"phase": "committing"})
            with runtime.database.write() as tx:
                operation = get_operation(tx.session, operation_id)
                asset = get_asset(tx.session, asset_id)
                row = get_file(tx.session, asset_id, file_id)
                if operation is None or asset is None or row is None or asset.row_version != expected_version:
                    raise AstroPhotoError(ErrorCode.REVISION_CONFLICT)
                current_files = list(
                    tx.session.scalars(
                        select(ManagedFile).where(ManagedFile.asset_id == asset_id).order_by(ManagedFile.position, ManagedFile.id)
                    )
                )
                entries = media_reading.inspect_asset_entries(runtime.files, asset.media_type, asset.name)
                if entries is None:
                    raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "repair_target_changed"})
                actual_entries = dict(entries)
                expected_published = FileIdentity(**published.fingerprint)
                if actual_entries.get(stored_filename) != expected_published:
                    raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "repair_target_changed"})
                known_names = {item.stored_filename for item in current_files}
                if set(actual_entries) - known_names:
                    raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "unregistered_file"})
                for current_file in current_files:
                    if current_file.id == file_id or current_file.id in missing_before:
                        continue
                    registered = FileIdentity(**current_file.registered_fingerprint)
                    if actual_entries.get(current_file.stored_filename) != registered:
                        raise AstroPhotoError(ErrorCode.REVISION_CONFLICT, details={"reason": "managed_file_changed"})
                row.registered_fingerprint = published.fingerprint
                asset.row_version += 1
                receipt = {
                    "asset_id": asset_id,
                    "file_id": file_id,
                    "repaired": True,
                    "row_version": asset.row_version,
                    "cleanup_pending": False,
                    "released_bytes": 0,
                }
                update_operation_item(tx.session, operation_id, 0, {"stage": "committed", "asset_id": asset_id, "result": receipt})
                update_operation(tx.session, operation_id, {"status": "running", "phase": "cleaning", "processed": 1, "receipt": receipt})
                tx.reference = {"operation_id": operation_id, "resource_id": asset_id, "file_id": file_id}
                tx.changed(ChangeScope.LIBRARY)
            database_committed = True
            _finish_management_operation(runtime, operation_id, status="completed", result=receipt)
    except AstroPhotoError as exc:
        if published is not None and not database_committed and exc.code != ErrorCode.WRITE_UNCONFIRMED:
            try:
                _rollback_published_repair(runtime, operation_id, published)
            except Exception:
                _mark_cleanup_pending(runtime, operation_id)
        elif staged is not None and published is None:
            try:
                media_staging.discard_staged(runtime.files, staged)
            except Exception:
                _mark_cleanup_pending(runtime, operation_id)
        if exc.code == ErrorCode.WRITE_UNCONFIRMED:
            _update_state(runtime, operation_id, status="unconfirmed", phase="committing")
        elif database_committed:
            _mark_cleanup_pending(runtime, operation_id)
        else:
            _finish_management_operation(
                runtime,
                operation_id,
                status="failed",
                result=None,
                error={
                    "code": exc.code.value,
                    "stage": "repair",
                    "reason_code": str((exc.details or {}).get("reason", "repair_failed")),
                    "request_id": None,
                },
            )
    except Exception as exc:
        if published is not None and not database_committed:
            try:
                _rollback_published_repair(runtime, operation_id, published)
            except Exception:
                _mark_cleanup_pending(runtime, operation_id)
        elif staged is not None and published is None:
            try:
                media_staging.discard_staged(runtime.files, staged)
            except Exception:
                _mark_cleanup_pending(runtime, operation_id)
        if database_committed:
            _mark_cleanup_pending(runtime, operation_id)
        else:
            _finish_management_operation(
                runtime,
                operation_id,
                status="failed",
                result=None,
                error={"code": "repair_failed", "stage": "repair", "reason_code": type(exc).__name__, "request_id": None},
            )
    finally:
        runtime._repair_sources.pop(operation_id, None)


def _rollback_published_repair(runtime: MediaRuntime, operation_id: int, published: PublishedFile) -> None:
    identity = FileIdentity(**published.fingerprint)
    with runtime.database.read() as session:
        page = list_operation_items(session, operation_id, limit=2)
        item = page.items[0] if page.items else None
        if item is None:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        cleanup_key = (item.intent or {}).get("cleanup_stage_key")
    if not isinstance(cleanup_key, str):
        cleanup_key = runtime.files.new_operation_stage_key(operation_id, 0)
    _update_item(runtime, operation_id, 0, stage="recovering", intent={"cleanup_stage_key": cleanup_key})
    if media_deletions.staged_file_exists(runtime.files, cleanup_key):
        media_deletions.recover_file_deletion(runtime.files, cleanup_key, published.relative_key, identity, restore=False)
        return
    deletion = media_deletions.stage_delete(
        runtime.files,
        published.relative_key,
        operation_id,
        identity,
        staged_key=cleanup_key,
    )
    media_deletions.purge_delete(runtime.files, deletion)
