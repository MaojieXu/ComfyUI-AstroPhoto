"""Resolve input files and publish workflow-scoped file collections."""

import json
from pathlib import Path
from uuid import UUID

from ...core.errors import StorageError
from ...storage.aggregation import aggregate
from ...storage.manager import source_stat
from ...storage.node_results import node_scope, tab_node_scope
from ...storage.paths import canonicalize_root, checked_path


def _asset_id(source):
    try:
        return str(UUID(source))
    except (AttributeError, TypeError, ValueError):
        return None


def resolve_file(storage, source):
    identifier = _asset_id(source)
    path = storage.assets.resolve_asset(identifier) if identifier else checked_path(source)
    if not identifier:
        source_stat(path)
    try:
        with path.open("rb"):
            pass
    except OSError as exc:
        raise StorageError("SOURCE_UNREADABLE", str(path)) from exc
    return path


def resolve_folder(storage, source):
    identifier = _asset_id(source)
    path = storage.assets.resolve_collection_folder(identifier) if identifier else canonicalize_root(source)
    if not path.is_dir():
        raise StorageError("SOURCE_NOT_FOUND", "Folder not found")
    return path


def result_scope(owner, metadata, node_id):
    """Resolve the cache scope one node execution publishes into."""
    if owner:
        if isinstance(owner, str) and owner.startswith("tab:"):
            return tab_node_scope(owner.removeprefix("tab:"), node_id)
        try:
            return str(UUID(owner))
        except (TypeError, ValueError) as exc:
            raise StorageError("INVALID_REQUEST", "Invalid node result scope") from exc
    workflow = metadata.get("workflow") if isinstance(metadata, dict) else None
    workflow_id = workflow.get("id") if isinstance(workflow, dict) else None
    return node_scope(workflow_id, node_id)


def collect_files(storage, entries, owner, checkpoint, progress):
    if any(not isinstance(path, str) or not path for path in entries):
        raise StorageError("INVALID_STORAGE_PATH", "Connect a file or folder path")
    directory, _ = _publish_collection(storage, entries, owner, checkpoint, progress)
    return directory


def extract_files(storage, folder_path, selection, owner, checkpoint, progress):
    folder = canonicalize_root(folder_path)
    try:
        names = json.loads(selection)
    except (TypeError, ValueError) as exc:
        raise StorageError("INVALID_REQUEST", "Select files from the input folder") from exc
    if (not isinstance(names, list) or not names or any(
            not isinstance(name, str) or not name or Path(name).name != name for name in names)
            or len(set(names)) != len(names)):
        raise StorageError("INVALID_REQUEST", "Select files from the input folder")
    entries = [folder / name for name in names]
    missing = [path.name for path in entries if not path.is_file()]
    if missing:
        raise StorageError("SOURCE_NOT_FOUND", "Selected file not found", details={"files": missing[:10]})
    directory, names = _publish_collection(storage, entries, owner, checkpoint, progress)
    return directory, directory / names[0] if len(names) == 1 else None


def _publish_collection(storage, entries, owner, checkpoint, progress):
    def check_cancelled():
        checkpoint()
        if storage.closing.is_set():
            raise StorageError("OPERATION_CANCELLED")

    scope = storage.node_results.for_scope(owner)
    with storage.formal_processing, scope.prepare() as temporary:
        work = Path(temporary)
        output = scope.output(work, "folder_path")
        output.parent.mkdir(parents=True, exist_ok=True)
        lease, mapping = aggregate(entries, output.parent, check_cancelled, progress)
        with lease:
            Path(lease.name).rename(output)
            check_cancelled()
            scope.publish(work, folders=(output,))
    return scope.output(scope.root, "folder_path"), [Path(target).name for _, target in mapping]
