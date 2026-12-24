"""Recovery imports for managed media."""

from __future__ import annotations

from sqlalchemy import select

from ....database.models.assets import ManagedFileRecord, MediaAssetRecord
from ....database.repositories.media_operations import (
    get_media_operation,
    list_media_operation_items,
    update_media_operation,
    update_media_operation_item,
)
from ....domain.equipment import name_key
from ....domain.operations import OperationStatus
from ....storage.media import MediaDirectoryIdentity, MediaFileIdentity, StagedMediaFile
from ....storage.media import deletions as media_deletions
from ....storage.media import publication as media_publication
from ....storage.media import reading as media_reading
from ....storage.media import staging as media_staging
from ..operations import _update_item
from ..recovery.snapshots import _operation_item_snapshot, _OperationItemSnapshot
from ..runtime import MediaRuntime


def _recover_import_operation(runtime: MediaRuntime, operation_id: int) -> None:
    with runtime.database.open_read_session() as session:
        operation = get_media_operation(session, operation_id)
        if operation is None or operation.media_operation_kind != "import":
            return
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
        append_result = receipt.get("append_result")
        committed = isinstance(append_result, dict) and isinstance(append_result.get("added_count"), int)
        registered: set[str] = set()
        if receipt.get("append") and not committed:
            if operation.target_asset_id is None or any(item.asset_id is not None for item in items):
                raise ValueError("Inconsistent append registration")
            registered = set(
                session.scalars(
                    select(ManagedFileRecord.stored_name_key).where(ManagedFileRecord.media_asset_id == operation.target_asset_id)
                )
            )

    recovered_items: list[int] = []
    if bool(receipt.get("append")):
        if committed:
            status: OperationStatus = "completed"
        else:
            _recover_append_files(runtime, operation_id, registered, items)
            status = "blocked"
    else:
        created_units = {item.unit_index for item in items if item.stage == "committed" and item.asset_id is not None}
        by_unit: dict[int, list[_OperationItemSnapshot]] = {}
        for item in items:
            by_unit.setdefault(item.unit_index, []).append(item)
        for unit_index, unit_items in by_unit.items():
            if unit_index in created_units:
                continue
            if any(item.asset_id is not None for item in unit_items):
                raise ValueError("Uncommitted import unit already has registered asset IDs")
            _recover_import_unit(runtime, operation_id, unit_items)
            recovered_items.extend(item.item_index for item in unit_items if item.result and not item.error)
        created_count = len(created_units)
        failed_count = len({item.unit_index for item in items if item.error})
        if created_count and created_count == len(by_unit) and not failed_count:
            status = "completed"
        elif created_count:
            status = "partial"
        elif failed_count:
            status = "failed"
        else:
            status = "blocked"

    error = (
        None
        if status == "completed"
        else {
            "code": "operation_requires_source_reselection",
            "stage": "startup_recovery",
            "reason_code": "external_source_not_resumed",
            "request_id": None,
        }
    )
    with runtime.database.open_write_transaction() as tx:
        # Clear only compensated checkpoints. A fingerprint alone is not a committed result.
        for index in recovered_items:
            update_media_operation_item(tx.database_write_session, operation_id, index, {"result": None})
        update_media_operation(
            tx.database_write_session,
            operation_id,
            {"status": status, "phase": "finished", "cleanup_pending": False, "error": error},
        )


def _recover_import_unit(runtime: MediaRuntime, operation_id: int, items: list[_OperationItemSnapshot]) -> None:
    if not items:
        return
    first = items[0]
    intent = first.intent or {}
    asset_name = intent.get("asset_name")
    media_type = intent.get("media_type")
    if not isinstance(asset_name, str) or media_type not in ("image", "sequence", "video"):
        raise ValueError("Interrupted import unit has no safe Asset target")

    expected_entries: dict[str, MediaFileIdentity] = {}
    raw_manifest = intent.get("expected_entries")
    if isinstance(raw_manifest, dict):
        expected_entries = {
            str(name): MediaFileIdentity.decode_file_identity(identity)
            for name, identity in raw_manifest.items()
            if isinstance(name, str) and isinstance(identity, dict)
        }
    else:
        for item in items:
            item_intent = item.intent or {}
            result = item.result or {}
            name = item_intent.get("stored_filename")
            fingerprint = result.get("fingerprint")
            if isinstance(name, str) and isinstance(fingerprint, dict):
                expected_entries[name] = MediaFileIdentity.decode_file_identity(fingerprint)

    stage_key = intent.get("asset_stage_key")
    directory_identity_data = intent.get("asset_stage_identity")
    directory_identity = (
        MediaDirectoryIdentity.decode_directory_identity(directory_identity_data) if isinstance(directory_identity_data, dict) else None
    )
    if isinstance(stage_key, str) and media_deletions.has_asset_directory_stage(runtime.files, stage_key):
        media_publication.remove_interrupted_asset_stage(
            runtime.files,
            stage_key,
            expected_entries,
            expected_directory_identity=directory_identity,
        )

    cleanup_stage_key = next(
        (str(item.intent["cleanup_stage_key"]) for item in items if item.intent and item.intent.get("cleanup_stage_key")),
        None,
    )
    if cleanup_stage_key is not None and media_deletions.has_asset_directory_stage(runtime.files, cleanup_stage_key):
        if len(expected_entries) != len(items):
            raise ValueError("Import cleanup stage has no complete manifest")
        media_deletions.recover_asset_removal(
            runtime.files,
            cleanup_stage_key,
            media_type,
            asset_name,
            expected_entries,
            should_restore_directory=False,
        )

    # A published directory may exist even when the worker crashed before it
    # persisted the `published` item stage. It is removable only when both the
    # complete file manifest and the operation-owned directory identity match.
    entries = media_reading.inspect_asset_entries(runtime.files, media_type, asset_name)
    if entries is not None:
        if len(expected_entries) != len(items) or directory_identity is None:
            raise ValueError("Published uncommitted import has no complete manifest")
        actual = dict(entries)
        if actual != expected_entries:
            raise ValueError("Published uncommitted import changed before recovery")
        with runtime.database.open_read_session() as session:
            existing = list(
                session.scalars(
                    select(MediaAssetRecord).where(
                        MediaAssetRecord.asset_media_type == media_type,
                        MediaAssetRecord.asset_name_key == name_key(asset_name),
                    )
                )
            )
        if existing:
            raise ValueError("Uncommitted import directory now belongs to a registered Asset")
        cleanup_stage_key = cleanup_stage_key or runtime.files.allocate_removal_stage_key(operation_id)
        _update_item(
            runtime,
            operation_id,
            first.item_index,
            stage="recovering",
            intent={"cleanup_stage_key": cleanup_stage_key},
        )
        if media_deletions.has_asset_directory_stage(runtime.files, cleanup_stage_key):
            media_deletions.recover_asset_removal(
                runtime.files,
                cleanup_stage_key,
                media_type,
                asset_name,
                expected_entries,
                should_restore_directory=False,
            )
        else:
            media_deletions.stage_asset_removal(
                runtime.files,
                media_type,
                asset_name,
                operation_id,
                expected_entries,
                requested_stage_key=cleanup_stage_key,
                expected_directory_identity=directory_identity,
            )
            media_deletions.recover_asset_removal(
                runtime.files,
                cleanup_stage_key,
                media_type,
                asset_name,
                expected_entries,
                should_restore_directory=False,
            )

    for item in items:
        _discard_import_stage_file(runtime, item)


def _discard_import_stage_file(runtime: MediaRuntime, item: _OperationItemSnapshot) -> None:
    intent = item.intent or {}
    stage_key = intent.get("stage_key")
    if not isinstance(stage_key, str) or not media_deletions.has_staged_file(runtime.files, stage_key):
        return
    fingerprint = (item.result or {}).get("fingerprint")
    if isinstance(fingerprint, dict):
        identity = MediaFileIdentity.decode_file_identity(fingerprint)
        media_staging.remove_staged_file(
            runtime.files, StagedMediaFile(stage_key, identity.media_size_bytes, identity.encode_file_identity())
        )
    else:
        raise ValueError("Interrupted upload has no persisted file identity")


def _recover_append_files(runtime: MediaRuntime, operation_id: int, registered: set[str], items: list[_OperationItemSnapshot]) -> None:
    conflict = None
    for item in items:
        intent = item.intent or {}
        result = item.result or {}
        stage_key = intent.get("stage_key")
        target = result.get("relative_key")
        fingerprint = result.get("fingerprint")
        name = intent.get("asset_name")
        filename = intent.get("stored_filename")
        try:
            if not isinstance(fingerprint, dict):
                if target is not None:
                    raise ValueError("Append target has no persisted identity")
                _discard_import_stage_file(runtime, item)
                continue
            if (
                not isinstance(stage_key, str)
                or not isinstance(name, str)
                or not isinstance(filename, str)
                or filename.casefold() in registered
                or target != runtime.files.build_asset_relative_key("sequence", name, filename)
            ):
                raise ValueError("Append target is unknown or already registered")
            identity = MediaFileIdentity.decode_file_identity(fingerprint)
            discard_append_file(
                runtime, operation_id, StagedMediaFile(stage_key, identity.media_size_bytes, identity.encode_file_identity()), target
            )
        except (OSError, ValueError, TypeError) as exc:
            # A replacement protects that file, but does not invalidate other frames' evidence.
            conflict = conflict or exc
    if conflict is not None:
        raise conflict


def discard_append_file(runtime: MediaRuntime, operation_id: int, staged: StagedMediaFile, target: str) -> None:
    """Reuse the recorded stage name so rollback itself is restartable without another checkpoint."""
    if not media_deletions.has_staged_file(runtime.files, staged.storage_relative_key):
        try:
            media_deletions.stage_file_deletion(
                runtime.files,
                target,
                operation_id,
                MediaFileIdentity.decode_file_identity(staged.staged_file_fingerprint),
                requested_stage_key=staged.storage_relative_key,
            )
        except FileNotFoundError:
            return
    media_staging.remove_staged_file(runtime.files, staged)
