"""Recovery imports for managed media."""

from __future__ import annotations

from sqlalchemy import select

from ....database.models.assets import Asset
from ....database.repositories.assets import get_operation, list_operation_items, update_operation
from ....domain.equipment import name_key
from ....domain.operations import OperationStatus
from ....storage.media import DirectoryIdentity, FileIdentity, StagedFile
from ....storage.media import deletions as media_deletions
from ....storage.media import publication as media_publication
from ....storage.media import reading as media_reading
from ....storage.media import staging as media_staging
from ..operations import _update_item
from ..recovery.snapshots import _operation_item_snapshot, _OperationItemSnapshot
from ..runtime import MediaRuntime


def _recover_import_operation(runtime: MediaRuntime, operation_id: int) -> None:
    with runtime.database.read() as session:
        operation = get_operation(session, operation_id)
        if operation is None or operation.kind != "import":
            return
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

    if bool(receipt.get("append")):
        append_result = receipt.get("append_result")
        if isinstance(append_result, dict) and isinstance(append_result.get("added_count"), int):
            status: OperationStatus = "completed"
        else:
            _recover_append_files(runtime, operation_id, items)
            status = "blocked"
    else:
        created_units = {
            int(result["unit_index"])
            for result in receipt.get("created", [])
            if isinstance(result, dict) and isinstance(result.get("unit_index"), int)
        }
        by_unit: dict[int, list[_OperationItemSnapshot]] = {}
        for item in items:
            by_unit.setdefault(item.unit_index, []).append(item)
        for unit_index, unit_items in by_unit.items():
            if unit_index in created_units:
                continue
            if any(item.asset_id is not None for item in unit_items):
                raise ValueError("Uncommitted import unit already has registered asset IDs")
            _recover_import_unit(runtime, operation_id, unit_items)
        created_count = len(receipt.get("created", []))
        failed_count = len(receipt.get("failed", []))
        planned_count = int(receipt.get("planned_asset_count", 0))
        remaining = receipt.get("remaining", [])
        if created_count >= planned_count and not failed_count and not remaining:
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
    with runtime.database.write() as tx:
        update_operation(
            tx.session,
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

    expected_entries: dict[str, FileIdentity] = {}
    raw_manifest = intent.get("expected_entries")
    if isinstance(raw_manifest, dict):
        expected_entries = {
            str(name): FileIdentity(**identity)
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
                expected_entries[name] = FileIdentity(**fingerprint)

    stage_key = intent.get("asset_stage_key")
    directory_identity_data = intent.get("asset_stage_identity")
    directory_identity = DirectoryIdentity(**directory_identity_data) if isinstance(directory_identity_data, dict) else None
    if isinstance(stage_key, str) and media_deletions.asset_directory_stage_exists(runtime.files, stage_key):
        media_publication.discard_interrupted_asset_stage(
            runtime.files,
            stage_key,
            expected_entries,
            directory_identity=directory_identity,
        )

    cleanup_stage_key = next(
        (str(item.intent["cleanup_stage_key"]) for item in items if item.intent and item.intent.get("cleanup_stage_key")),
        None,
    )
    if cleanup_stage_key is not None and media_deletions.asset_directory_stage_exists(runtime.files, cleanup_stage_key):
        if len(expected_entries) != len(items):
            raise ValueError("Import cleanup stage has no complete manifest")
        media_deletions.recover_asset_removal(
            runtime.files,
            cleanup_stage_key,
            media_type,
            asset_name,
            expected_entries,
            restore=False,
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
        with runtime.database.read() as session:
            existing = list(
                session.scalars(
                    select(Asset).where(
                        Asset.media_type == media_type,
                        Asset.name_key == name_key(asset_name),
                    )
                )
            )
        if existing:
            raise ValueError("Uncommitted import directory now belongs to a registered Asset")
        cleanup_stage_key = cleanup_stage_key or runtime.files.new_asset_removal_stage_key(operation_id)
        _update_item(
            runtime,
            operation_id,
            first.item_index,
            stage="recovering",
            intent={"cleanup_stage_key": cleanup_stage_key},
        )
        if media_deletions.asset_directory_stage_exists(runtime.files, cleanup_stage_key):
            media_deletions.recover_asset_removal(
                runtime.files,
                cleanup_stage_key,
                media_type,
                asset_name,
                expected_entries,
                restore=False,
            )
        else:
            media_deletions.stage_asset_removal(
                runtime.files,
                media_type,
                asset_name,
                operation_id,
                expected_entries,
                staged_key=cleanup_stage_key,
                expected_directory_identity=directory_identity,
            )
            media_deletions.recover_asset_removal(
                runtime.files,
                cleanup_stage_key,
                media_type,
                asset_name,
                expected_entries,
                restore=False,
            )

    for item in items:
        _discard_import_stage_file(runtime, item)


def _discard_import_stage_file(runtime: MediaRuntime, item: _OperationItemSnapshot) -> None:
    intent = item.intent or {}
    stage_key = intent.get("stage_key")
    if not isinstance(stage_key, str) or not media_deletions.staged_file_exists(runtime.files, stage_key):
        return
    fingerprint = (item.result or {}).get("fingerprint")
    if isinstance(fingerprint, dict):
        identity = FileIdentity(**fingerprint)
        media_staging.discard_staged(runtime.files, StagedFile(stage_key, identity.size_bytes, identity.sha256, identity.as_json()))
    else:
        raise ValueError("Interrupted upload has no persisted file identity")


def _recover_append_files(runtime: MediaRuntime, operation_id: int, items: list[_OperationItemSnapshot]) -> None:
    for item in items:
        intent = item.intent or {}
        result = item.result or {}
        relative_key = result.get("relative_key")
        fingerprint = result.get("fingerprint")
        stage_key = intent.get("stage_key")
        cleanup_key = intent.get("cleanup_stage_key")
        identity = FileIdentity(**fingerprint) if isinstance(fingerprint, dict) else None

        if isinstance(cleanup_key, str) and media_deletions.staged_file_exists(runtime.files, cleanup_key):
            if not isinstance(relative_key, str) or identity is None:
                raise ValueError("Append cleanup stage has no registered file identity")
            media_deletions.recover_file_deletion(runtime.files, cleanup_key, relative_key, identity, restore=False)
            continue

        if isinstance(relative_key, str) and identity is not None:
            try:
                actual = media_reading.inspect(runtime.files, relative_key)
            except FileNotFoundError:
                actual = None
            if actual is not None:
                if actual != identity:
                    raise ValueError("Uncommitted append file identity changed")
                if not isinstance(stage_key, str):
                    stage_key = runtime.files.new_operation_stage_key(operation_id, item.item_index)
                _update_item(
                    runtime,
                    operation_id,
                    item.item_index,
                    stage="recovering",
                    intent={"cleanup_stage_key": stage_key},
                )
                media_deletions.stage_delete(runtime.files, relative_key, operation_id, identity, staged_key=stage_key)
                media_deletions.recover_file_deletion(runtime.files, stage_key, relative_key, identity, restore=False)
                continue

        if (
            not isinstance(relative_key, str)
            and identity is not None
            and isinstance(intent.get("asset_name"), str)
            and intent.get("media_type") in ("image", "sequence", "video")
            and isinstance(intent.get("stored_filename"), str)
        ):
            relative_key = runtime.files.asset_relative_key(intent["media_type"], intent["asset_name"], intent["stored_filename"])
            try:
                actual = media_reading.inspect(runtime.files, relative_key)
            except FileNotFoundError:
                actual = None
            if actual is not None:
                if actual != identity:
                    raise ValueError("Uncommitted append file identity changed")
                cleanup_key = (
                    str(stage_key) if isinstance(stage_key, str) else runtime.files.new_operation_stage_key(operation_id, item.item_index)
                )
                _update_item(
                    runtime,
                    operation_id,
                    item.item_index,
                    stage="recovering",
                    intent={"cleanup_stage_key": cleanup_key},
                )
                media_deletions.stage_delete(runtime.files, relative_key, operation_id, identity, staged_key=cleanup_key)
                media_deletions.recover_file_deletion(runtime.files, cleanup_key, relative_key, identity, restore=False)
                continue

        _discard_import_stage_file(runtime, item)
