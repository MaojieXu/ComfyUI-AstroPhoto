"""Remove a workspace and only the records and files it owns."""

import hashlib
import json
from pathlib import Path

from sqlalchemy import delete, select, update

from ...core.config import read_json
from ...core.errors import StorageError
from ...database.catalog_models import CalibrationBinding, CalibrationMaster, CollectionDirectory, Subframe, SubframeCollection
from ...database.library_models import AssetImportFrame, FormalOutput, LibraryRecord
from ...database.models import Asset, AssetLocation
from ...storage.config import load_storage_settings, write_storage_settings
from ...storage.locations import formal_receipt_key
from ...storage.manager import fingerprint, source_stat
from ...storage.paths import checked_path, safe_join_workspace
from ..catalog.writes import touch_collection
from . import managed_queries, managed_writes, writes
from .managed_delete import ManagedDeletion, deletion_session


def removal_impact(runtime, workspace, revision):
    with runtime.db.session(transaction="read") as session:
        row = runtime.workspaces.check_removal(session, workspace, revision)
        return _inspect(runtime, session, row)[0]


def remove_workspace(runtime, workspace, revision, approval):
    registry = runtime.workspaces
    with registry.lease(workspace), registry.lock(), deletion_session(runtime) as (session, files):
        row = registry.check_removal(session, workspace, revision)
        impact, root, groups, outputs, candidates = _inspect(runtime, session, row)
        if impact["impact_revision"] != approval:
            raise StorageError("REVISION_CONFLICT", "Storage location deletion impact changed")
        ids = impact["asset_ids"]
        settings = _remaining_settings(registry, workspace)
        if root is not None:
            for key, candidate in candidates:
                registry.verify_location(workspace, root)
                files.remove(key, candidate)
        _remove_asset_records(session, ids)
        _remove_groups(session, groups)
        session.execute(delete(CollectionDirectory).where(CollectionDirectory.workspace_id == workspace))
        for output in outputs:
            session.execute(delete(FormalOutput).where(FormalOutput.id == output.id))
        for start in range(0, len(ids), 500):
            session.execute(update(FormalOutput).where(FormalOutput.source_id.in_(ids[start:start + 500]))
                            .values(source_id=None))
        # Keep the surviving default valid if the database commit is interrupted.
        if settings is not None:
            write_storage_settings(runtime.root, settings, settings["revision"])
        session.delete(row)
    registry.forget_evidence(workspace)
    return {"removed": True}


def _inspect(runtime, session, row):
    registry = runtime.workspaces
    status = registry.check_status(row, inspect_contents=False)["underlying_status"]
    if status not in {"offline", "online"}:
        raise StorageError(f"WORKSPACE_{status.upper()}")
    root = Path(row.root_path) if status == "online" else None
    if root is not None:
        registry.verify_location(row.id, root)
    assets = session.execute(select(Asset.id, Asset.name, AssetLocation.relative_key)
                             .join(AssetLocation, AssetLocation.asset_id == Asset.id)
                             .where(AssetLocation.workspace_id == row.id).order_by(Asset.id)).all()
    ids = [item.id for item in assets]
    locations = managed_queries.file_locations(session, ids)
    ids_set = set(ids)
    groups = _affected_groups(session, row.id, ids_set)
    outputs = list(session.scalars(select(FormalOutput).where(FormalOutput.workspace_id == row.id)
                                   .order_by(FormalOutput.id)))
    empty_groups = {group.id for group, remaining in groups if not remaining}
    related = ids_set | empty_groups
    bindings = sorted(
        (cid, mid, collection, master)
        for cid, mid, collection, master in session.execute(
            select(CalibrationBinding.collection_id, CalibrationBinding.master_id,
                   SubframeCollection.name, CalibrationMaster.name)
            .join(SubframeCollection, SubframeCollection.id == CalibrationBinding.collection_id)
            .join(CalibrationMaster, CalibrationMaster.id == CalibrationBinding.master_id))
        if mid in ids_set or cid in empty_groups
    )
    projects = sorted(managed_queries.affected_projects(session, sorted(related)), key=lambda item: item["id"])
    sources = managed_queries.affected_sources(session, None, ids_set, related)
    candidates = []
    if root is not None:
        files = ManagedDeletion(runtime, None)
        candidates = [(key, files._prepare(session, key, location, root=root)) for key, location in locations]
        candidates.extend(_output_files(runtime, root, outputs, {item.relative_key for item in assets}))
    impact = {"name": row.name, "path": row.root_path, "offline": root is None, "asset_ids": ids,
              "files": sorted({item.relative_key for item in assets} | {item.relative_key for item in outputs}
                              | {key for output in outputs if (key := formal_receipt_key(output))}),
              "projects": sorted({item["project"] + " / " + item["name"] for item in projects}),
              "calibrations": sorted({f"{collection} / {master}" for _, _, collection, master in bindings})}
    snapshot = (row.revision, impact, projects, bindings,
                sorted(sources, key=lambda item: (item["id"], item.get("field", ""))),
                [(group.id, group.revision, remaining) for group, remaining in groups],
                [(output.id, output.provenance) for output in outputs],
                [(key, candidate[3], candidate[5]) for key, candidate in candidates])
    impact["impact_revision"] = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
    return impact, root, groups, outputs, candidates


def _affected_groups(session, workspace, ids):
    claimed = set(session.scalars(select(CollectionDirectory.collection_id)
                                  .where(CollectionDirectory.workspace_id == workspace)))
    members = {}
    for frame, group in session.execute(select(Subframe.id, Subframe.collection_id)):
        members.setdefault(group, set()).add(frame)
    affected = claimed | {group for group, frames in members.items() if frames & ids}
    return [(session.get(SubframeCollection, group), sorted(members.get(group, set()) - ids))
            for group in sorted(affected)]


def _remove_groups(session, groups):
    for group, remaining in groups:
        if remaining:
            touch_collection(session, group)
        else:
            managed_writes.remove_collection(session, group, [])


def _remove_asset_records(session, ids):
    import_groups = set()
    for start in range(0, len(ids), 500):
        import_groups.update(session.scalars(select(AssetImportFrame.group_id)
                             .where(AssetImportFrame.asset_id.in_(ids[start:start + 500]))))
    writes.remove_assets(session, ids)
    for group_id in import_groups:
        if not session.scalar(select(AssetImportFrame.asset_id).where(AssetImportFrame.group_id == group_id).limit(1)):
            session.execute(delete(LibraryRecord).where(LibraryRecord.id == group_id,
                                                        LibraryRecord.kind == "import_group"))


def _remaining_settings(registry, workspace):
    settings = load_storage_settings(registry.root)
    remaining = [row for row in registry.ordered() if row.id != workspace]
    if settings["workspace"]["default_workspace_id"] == workspace:
        replacement = next((row for row in remaining if registry.check_status(
            row, inspect_contents=False)["status"] == "online"), remaining[0])
        settings["workspace"]["default_workspace_id"] = replacement.id
    elif workspace not in (settings.get("workspace_order") or []) and workspace not in settings.get("location_quotas", {}):
        return None
    if settings.get("workspace_order") is not None:
        settings["workspace_order"] = [row.id for row in remaining]
    settings.get("location_quotas", {}).pop(workspace, None)
    return settings


def _output_files(runtime, root, outputs, asset_keys):
    for output in outputs:
        if not output.relative_key.startswith("outputs/"):
            raise StorageError("MANAGED_FILE_OWNERSHIP_UNKNOWN")
        if output.relative_key not in asset_keys:
            yield _output_candidate(runtime, root, output, output.relative_key, "output")
        if key := formal_receipt_key(output):
            yield _output_candidate(runtime, root, output, key, "receipt")


def _output_candidate(runtime, root, output, key, kind):
    path = safe_join_workspace(root, key)
    marker = checked_path(runtime.root / "runtime" / f"workspace-delete-{output.id}-{kind}.json")
    previous = read_json(marker) if marker.exists() else None
    target = {"workspace": output.workspace_id, "key": key}
    if previous is not None and previous.get("target") != target:
        raise StorageError("RECOVERY_REQUIRED")
    try:
        info = source_stat(path)
    except StorageError as exc:
        if exc.code != "SOURCE_NOT_FOUND" or previous is None:
            raise
        return key, (key, path, marker, previous, False, False)
    if info.st_nlink != 1:
        raise StorageError("MANAGED_FILE_SHARED")
    if kind == "receipt":
        receipt = read_json(path)
        expected = {"instance_id": runtime.workspaces.instance_id, "workspace_id": output.workspace_id,
                    "run_id": output.id, "producer": output.provenance["producer"], "state": "completed",
                    "command_id": output.provenance.get("command_id")}
        if any(receipt.get(field) != value for field, value in expected.items()):
            raise StorageError("MANAGED_FILE_OWNERSHIP_UNKNOWN")
    elif (info.st_size, info.st_mtime_ns) != (output.provenance.get("size_bytes"), output.provenance.get("mtime_ns")):
        raise StorageError("SOURCE_CHANGED")
    intent = {"target": target, "identity": fingerprint(info)}
    if previous is not None and previous != intent:
        raise StorageError("SOURCE_CHANGED")
    return key, (key, path, marker, intent, False, True)
