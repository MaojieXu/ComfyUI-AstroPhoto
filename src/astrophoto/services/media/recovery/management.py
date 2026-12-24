"""Recovery management for managed media."""

from __future__ import annotations

from ....database.repositories.assets import get_asset_file, get_asset_record
from ....database.repositories.media_operations import get_media_operation, list_media_operation_items
from ....domain.operations import MediaOperationKind
from ....storage.media import MediaFileIdentity, StagedMediaFile
from ....storage.media import deletions as media_deletions
from ....storage.media import reading as media_reading
from ....storage.media import staging as media_staging
from ..operations import _finish_management_operation
from ..recovery.snapshots import _AssetSnapshot, _operation_item_snapshot, _OperationItemSnapshot
from ..repair import _commit_repair
from ..runtime import MediaRuntime


def _recover_management_operation(runtime: MediaRuntime, operation_id: int, kind: MediaOperationKind) -> None:
    with runtime.database.open_read_session() as session:
        operation = get_media_operation(session, operation_id)
        if operation is None or operation.media_operation_kind != kind:
            return
        asset_row = get_asset_record(session, operation.target_asset_id) if operation.target_asset_id else None
        asset = (
            _AssetSnapshot(asset_row.media_asset_id, asset_row.media_asset_name, asset_row.asset_media_type, asset_row.asset_row_version)
            if asset_row is not None
            else None
        )
        items: list[_OperationItemSnapshot] = []
        cursor = None
        while True:
            page = list_media_operation_items(
                session,
                operation_id,
                after_operation_item_index=cursor,
                maximum_item_count=max(100, runtime.settings.max_plan_items),
            )
            items.extend(_operation_item_snapshot(item) for item in page.page_item_records)
            cursor = page.next_page_cursor
            if cursor is None:
                break
        receipt = dict(operation.media_operation_receipt or {})

    if kind == "delete":
        _recover_asset_delete(runtime, operation_id, asset, items, receipt)
    elif kind == "delete_frame":
        _recover_frame_delete(runtime, operation_id, asset, items, receipt)
    elif kind == "repair":
        _recover_file_repair(runtime, operation_id, asset, items, receipt)


def _recover_asset_delete(
    runtime: MediaRuntime, operation_id: int, asset: _AssetSnapshot | None, items: list[_OperationItemSnapshot], receipt: dict[str, object]
) -> None:
    if asset is None and receipt.get("deleted") is not True:
        raise ValueError("Asset row disappeared without a committed delete receipt")
    if asset is not None and receipt.get("deleted") is True:
        raise ValueError("Asset row remains after a committed delete receipt")
    intent = next((item.intent or {} for item in items), {})
    asset_name = asset.name if asset is not None else intent.get("asset_name")
    media_type = asset.media_type if asset is not None else intent.get("media_type")
    stage_key = next(
        (str(item.intent["stage_key"]) for item in items if item.intent and item.intent.get("stage_key")),
        None,
    )
    released_bytes = 0
    if stage_key is not None and media_deletions.has_asset_directory_stage(runtime.files, stage_key):
        if not isinstance(asset_name, str) or media_type not in ("image", "sequence", "video"):
            raise ValueError("Persisted asset removal has no safe target")
        expected_entries = {
            str(item.intent["stored_filename"]): MediaFileIdentity.decode_file_identity(item.intent["file_identity"])
            for item in items
            if item.file_id is not None
            and item.intent
            and not bool(item.intent.get("missing"))
            and isinstance(item.intent.get("stored_filename"), str)
            and isinstance(item.intent.get("file_identity"), dict)
        }
        released_bytes = media_deletions.recover_asset_removal(
            runtime.files,
            stage_key,
            media_type,
            asset_name,
            expected_entries,
            should_restore_directory=asset is not None,
        )
    if asset is not None:
        _finish_management_operation(
            runtime,
            operation_id,
            status="blocked",
            cleanup_pending=False,
            result=None,
            error={
                "code": "asset_delete_interrupted",
                "stage": "startup_recovery",
                "reason_code": "deletion_not_committed_confirm_again",
                "request_id": None,
            },
        )
        return
    _finish_management_operation(
        runtime,
        operation_id,
        status="completed",
        result={
            "id": int(receipt.get("id", 0)),
            "deleted": True,
            "managed_file_count": int(receipt.get("managed_file_count", 0)),
            "cleanup_pending": False,
            "released_bytes": released_bytes,
        },
    )


def _recover_frame_delete(
    runtime: MediaRuntime, operation_id: int, asset: _AssetSnapshot | None, items: list[_OperationItemSnapshot], receipt: dict[str, object]
) -> None:
    item = items[0] if items else None
    if item is None or not item.intent:
        raise ValueError("Persisted frame deletion has no item intent")
    intent = item.intent
    stage_key = intent.get("stage_key")
    relative_key = intent.get("relative_key")
    identity_data = intent.get("file_identity")
    released_bytes = 0
    staged = isinstance(stage_key, str) and media_deletions.has_staged_file(runtime.files, stage_key)
    row_exists = False
    if asset is not None and item.file_id is not None:
        with runtime.database.open_read_session() as session:
            row_exists = get_asset_file(session, asset.id, item.file_id) is not None
    if row_exists and receipt.get("deleted") is True:
        raise ValueError("Frame row remains after a committed delete receipt")
    if not row_exists and receipt.get("deleted") is not True:
        raise ValueError("Sequence frame disappeared without a committed delete receipt")
    if staged:
        if not isinstance(relative_key, str) or not isinstance(identity_data, dict):
            raise ValueError("Persisted frame deletion has no safe file identity")
        deleted_file_identity = MediaFileIdentity.decode_file_identity(identity_data)
        if row_exists:
            media_deletions.restore_staged_file(runtime.files, str(stage_key), relative_key, deleted_file_identity)
        else:
            released_bytes = media_deletions.remove_staged_file(
                runtime.files,
                str(stage_key),
                relative_key,
                deleted_file_identity,
            )
    if row_exists:
        _finish_management_operation(
            runtime,
            operation_id,
            status="blocked",
            cleanup_pending=False,
            result=None,
            error={
                "code": "frame_delete_interrupted",
                "stage": "startup_recovery",
                "reason_code": "deletion_not_committed_confirm_again",
                "request_id": None,
            },
        )
        return
    receipt.update({"deleted": True, "cleanup_pending": False, "released_bytes": released_bytes})
    _finish_management_operation(runtime, operation_id, status="completed", result=receipt)


def _recover_file_repair(
    runtime: MediaRuntime, operation_id: int, asset: _AssetSnapshot | None, items: list[_OperationItemSnapshot], receipt: dict[str, object]
) -> None:
    item = items[0] if items else None
    if asset is None or item is None or not item.intent or item.file_id is None:
        raise ValueError("Persisted repair has no current target")
    intent = item.intent
    relative_key = intent.get("relative_key")
    if not isinstance(relative_key, str):
        raise ValueError("Persisted repair has no relative target")
    staged = intent.get("staged_fingerprint")
    candidate = MediaFileIdentity.decode_file_identity(staged) if isinstance(staged, dict) else None
    if intent.get("published_fingerprint", staged) != staged:
        raise ValueError("Repair publication differs from staged identity")
    try:
        identity = media_reading.read_managed_file_identity(runtime.files, relative_key)
    except FileNotFoundError:
        identity = None

    if receipt.get("repaired") is True:
        with runtime.database.open_read_session() as session:
            row = get_asset_file(session, asset.id, item.file_id)
            if (
                item.stage != "committed"
                or candidate is None
                or identity != candidate
                or row is None
                or row.managed_file_registered_fingerprint != staged
                or row.managed_file_size_bytes != candidate.media_size_bytes
                or asset.row_version != receipt.get("row_version")
            ):
                raise ValueError("Repair row and operation receipt disagree")
        _finish_management_operation(runtime, operation_id, status="completed", result=receipt)
        return

    cleanup_key = intent.get("cleanup_stage_key")
    if isinstance(cleanup_key, str):
        if candidate is None:
            raise ValueError("Repair rollback has no persisted identity")
        if media_deletions.has_staged_file(runtime.files, cleanup_key):
            media_deletions.remove_staged_file(runtime.files, cleanup_key, relative_key, candidate)
        elif identity == candidate:
            deletion = media_deletions.stage_file_deletion(
                runtime.files, relative_key, operation_id, candidate, requested_stage_key=cleanup_key
            )
            media_deletions.remove_staged_file(
                runtime.files, deletion.deletion_stage_key, deletion.original_relative_key, deletion.expected_file_identity
            )
    elif identity is not None and identity == candidate:
        result = _commit_repair(runtime, operation_id, asset.id, item.file_id, identity)
        _finish_management_operation(runtime, operation_id, status="completed", result=result)
        return

    stage_key = intent.get("stage_key")
    if isinstance(stage_key, str) and media_deletions.has_staged_file(runtime.files, stage_key):
        if candidate is None:
            raise ValueError("Repair stage identity was not persisted")
        media_staging.remove_staged_file(
            runtime.files, StagedMediaFile(stage_key, candidate.media_size_bytes, candidate.encode_file_identity())
        )
    _finish_management_operation(
        runtime,
        operation_id,
        status="blocked",
        cleanup_pending=False,
        result=None,
        error={
            "code": "repair_source_reselection_required",
            "stage": "startup_recovery",
            "reason_code": "external_source_not_resumed",
            "request_id": None,
        },
    )
