"""Recovery management for managed media."""

from __future__ import annotations

from sqlalchemy import select

from ....database.models.assets import ManagedFile
from ....database.repositories.assets import (
    get_asset,
    get_file,
    get_operation,
    list_operation_items,
    update_operation,
    update_operation_item,
)
from ....database.session import ChangeScope
from ....domain.operations import MediaOperationKind
from ....storage.media import FileIdentity, StagedFile
from ....storage.media import deletions as media_deletions
from ....storage.media import reading as media_reading
from ....storage.media import staging as media_staging
from ..operations import _finish_management_operation
from ..recovery.snapshots import _AssetSnapshot, _operation_item_snapshot, _OperationItemSnapshot
from ..runtime import MediaRuntime


def _recover_management_operation(runtime: MediaRuntime, operation_id: int, kind: MediaOperationKind) -> None:
    with runtime.database.read() as session:
        operation = get_operation(session, operation_id)
        if operation is None or operation.kind != kind:
            return
        asset_row = get_asset(session, operation.target_asset_id) if operation.target_asset_id else None
        asset = _AssetSnapshot(asset_row.id, asset_row.name, asset_row.media_type, asset_row.row_version) if asset_row is not None else None
        items: list[_OperationItemSnapshot] = []
        cursor = None
        while True:
            page = list_operation_items(
                session,
                operation_id,
                after=cursor,
                limit=max(100, runtime.settings.max_plan_items),
            )
            items.extend(_operation_item_snapshot(item) for item in page.items)
            cursor = page.next_key
            if cursor is None:
                break
        receipt = dict(operation.receipt or {})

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
    if stage_key is not None and media_deletions.asset_directory_stage_exists(runtime.files, stage_key):
        if not isinstance(asset_name, str) or media_type not in ("image", "sequence", "video"):
            raise ValueError("Persisted asset removal has no safe target")
        expected_entries = {
            str(item.intent["stored_filename"]): FileIdentity(**item.intent["file_identity"])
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
            restore=asset is not None,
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
    staged = isinstance(stage_key, str) and media_deletions.staged_file_exists(runtime.files, stage_key)
    row_exists = False
    if asset is not None and item.file_id is not None:
        with runtime.database.read() as session:
            row_exists = get_file(session, asset.id, item.file_id) is not None
    if row_exists and receipt.get("deleted") is True:
        raise ValueError("Frame row remains after a committed delete receipt")
    if not row_exists and receipt.get("deleted") is not True:
        raise ValueError("Sequence frame disappeared without a committed delete receipt")
    if staged:
        if not isinstance(relative_key, str) or not isinstance(identity_data, dict):
            raise ValueError("Persisted frame deletion has no safe file identity")
        released_bytes = media_deletions.recover_file_deletion(
            runtime.files,
            str(stage_key),
            relative_key,
            FileIdentity(**identity_data),
            restore=row_exists,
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
    expected_version = int(intent["expected_version"])
    expected_hash = str(intent["expected_sha256"])
    expected_size = int(intent["expected_size_bytes"])
    row_id = item.file_id
    relative_key = intent.get("relative_key")
    candidate_data = intent.get("published_fingerprint") or intent.get("staged_fingerprint")
    stage_key = intent.get("stage_key")
    if not isinstance(relative_key, str):
        raise ValueError("Persisted repair has no relative target")

    identity: FileIdentity | None = None
    try:
        identity = media_reading.inspect(runtime.files, relative_key)
    except FileNotFoundError:
        identity = None

    with runtime.database.write() as tx:
        current_asset = get_asset(tx.session, asset.id)
        row = get_file(tx.session, asset.id, row_id)
        operation = get_operation(tx.session, operation_id)
        if current_asset is None or row is None or operation is None:
            raise ValueError("Repair target or operation disappeared during recovery")
        if identity is not None and isinstance(candidate_data, dict):
            candidate = FileIdentity(**candidate_data)
            if identity == candidate and identity.sha256 == expected_hash and identity.size_bytes == expected_size:
                already_committed = row.registered_fingerprint == candidate.as_json()
                if already_committed:
                    if receipt.get("repaired") is not True or current_asset.row_version != expected_version + 1:
                        raise ValueError("Repair row and operation receipt disagree")
                else:
                    if current_asset.row_version != expected_version or row.content_sha256 != expected_hash:
                        raise ValueError("Repair database state changed before recovery")
                    current_files = list(
                        tx.session.scalars(
                            select(ManagedFile).where(ManagedFile.asset_id == asset.id).order_by(ManagedFile.position, ManagedFile.id)
                        )
                    )
                    entries = media_reading.inspect_asset_entries(runtime.files, current_asset.media_type, current_asset.name)
                    if entries is None:
                        raise ValueError("Repair target directory disappeared during recovery")
                    actual_entries = dict(entries)
                    known_names = {current_file.stored_filename for current_file in current_files}
                    if set(actual_entries) - known_names:
                        raise ValueError("Repair target contains unregistered files")
                    missing_before = {int(value) for value in intent.get("missing_file_ids", [])}
                    for current_file in current_files:
                        if current_file.id == row_id or current_file.id in missing_before:
                            continue
                        registered = FileIdentity(**current_file.registered_fingerprint)
                        if actual_entries.get(current_file.stored_filename) != registered:
                            raise ValueError("Another managed file changed during repair recovery")
                    row.registered_fingerprint = candidate.as_json()
                    current_asset.row_version += 1
                    tx.changed(ChangeScope.LIBRARY)
                result = {
                    "asset_id": asset.id,
                    "file_id": row_id,
                    "repaired": True,
                    "row_version": current_asset.row_version,
                    "cleanup_pending": False,
                    "released_bytes": 0,
                }
                update_operation_item(tx.session, operation_id, item.item_index, {"stage": "committed", "result": result})
                update_operation(
                    tx.session,
                    operation_id,
                    {
                        "status": "completed",
                        "phase": "finished",
                        "processed": 1,
                        "receipt": result,
                        "cleanup_pending": False,
                        "error": None,
                    },
                )
                tx.reference = {"resource_id": asset.id, "operation_id": operation_id, "file_id": row_id}
                return

    if isinstance(stage_key, str) and media_deletions.staged_file_exists(runtime.files, stage_key):
        if not isinstance(candidate_data, dict):
            raise ValueError("Repair stage identity was not persisted")
        candidate = FileIdentity(**candidate_data)
        media_staging.discard_staged(runtime.files, StagedFile(stage_key, candidate.size_bytes, candidate.sha256, candidate.as_json()))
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
