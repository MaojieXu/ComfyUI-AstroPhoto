"""Resolve input files and publish workflow-scoped file collections."""

import json
from pathlib import Path
from uuid import UUID

from ...core.errors import FailureEvidence, StorageError
from ...storage.aggregation import aggregate
from ...storage.manager import source_stat
from ...storage.node_results import node_scope, tab_node_scope
from ...storage.paths import canonicalize_root, checked_path
from .extract_failures import extract_stage


def _asset_id(source):
    try:
        return str(UUID(source))
    except (AttributeError, TypeError, ValueError):
        return None


def resolve_file(storage, source):
    """Resolve a local path or registered asset id to one readable file."""
    identifier = _asset_id(source)
    if identifier:
        try:
            path = storage.assets.resolve_asset(identifier)
        except StorageError as exc:
            reason = "asset_not_found" if exc.code in {"ASSET_NOT_FOUND", "LIBRARY_RECORD_NOT_FOUND"} else "source_unreadable"
            raise StorageError(exc.code, str(exc), details=exc.details,
                               diagnostic=FailureEvidence("resolve_source", reason,
                                                          {"source_kind": "registered_asset"})) from exc
        source_kind = "registered_asset"
    else:
        try:
            path = checked_path(source)
        except StorageError as exc:
            raise StorageError(exc.code, "The file path is not a usable local path",
                               details=exc.details,
                               diagnostic=FailureEvidence("resolve_source", "source_path_invalid")) from exc
        source_kind = "local_file"
        try:
            source_stat(path)
        except StorageError as exc:
            reason = "source_file_not_found" if exc.code == "SOURCE_NOT_FOUND" else "source_unreadable"
            raise StorageError(exc.code, "The selected file does not exist" if reason == "source_file_not_found"
                               else "The selected file cannot be read",
                               diagnostic=FailureEvidence("resolve_source", reason,
                                                          {"source_kind": source_kind})) from exc
    try:
        with path.open("rb"):
            pass
    except OSError as exc:
        raise StorageError("SOURCE_UNREADABLE", "The selected file exists but cannot be opened",
                           diagnostic=FailureEvidence("read_source", "source_open_failed",
                                                      {"source_kind": source_kind})) from exc
    return path


def resolve_import_source(storage, source):
    """Resolve a node's import connection to an existing file or folder."""
    identifier = _asset_id(source)
    if identifier:
        try:
            path = storage.assets.resolve_asset(identifier)
        except StorageError:
            try:
                path = storage.assets.resolve_collection_folder(identifier)
            except StorageError as exc:
                raise StorageError(exc.code, "The connected asset is not registered",
                                   diagnostic=FailureEvidence("resolve_source", "asset_not_found",
                                                              {"source_kind": "registered_asset"})) from exc
            return path
        return path
    try:
        path = checked_path(source)
    except StorageError as exc:
        raise StorageError(exc.code, "The connected path is not a usable local path",
                           diagnostic=FailureEvidence("resolve_source", "source_path_invalid")) from exc
    if not path.is_file() and not path.is_dir():
        raise StorageError("SOURCE_NOT_FOUND", "The connected path does not exist",
                           diagnostic=FailureEvidence("resolve_source", "source_file_not_found"))
    return path


def resolve_folder(storage, source):
    """Resolve a local folder path or registered collection id to a directory."""
    identifier = _asset_id(source)
    if identifier:
        try:
            path = storage.assets.resolve_collection_folder(identifier)
        except StorageError as exc:
            reason = "asset_not_found" if exc.code in {"ASSET_NOT_FOUND", "LIBRARY_RECORD_NOT_FOUND"} else "source_unreadable"
            raise StorageError(exc.code, "The selected collection is not registered",
                               details=exc.details,
                               diagnostic=FailureEvidence("resolve_source", reason,
                                                          {"source_kind": "registered_collection"})) from exc
        if not path.is_dir():
            raise StorageError("SOURCE_NOT_FOUND", "The registered collection folder is missing",
                               diagnostic=FailureEvidence("resolve_source", "source_folder_missing",
                                                          {"source_kind": "registered_collection"}))
        return path
    try:
        path = checked_path(source)
        if path.is_file():
            raise NotADirectoryError
        path = canonicalize_root(path)
    except NotADirectoryError as exc:
        raise StorageError("SOURCE_NOT_FOUND", "The selected path is a file, expected a folder",
                           diagnostic=FailureEvidence("resolve_source", "source_path_not_folder",
                                                      {"source_kind": "local_folder"})) from exc
    except StorageError as exc:
        raise StorageError(exc.code, "The folder path is not a usable local path",
                           details=exc.details,
                           diagnostic=FailureEvidence("resolve_source", "source_path_invalid")) from exc
    if not path.is_dir():
        raise StorageError("SOURCE_NOT_FOUND", "The selected folder is missing",
                           diagnostic=FailureEvidence("resolve_source", "source_folder_missing",
                                                      {"source_kind": "local_folder"}))
    return path


def result_scope(owner, metadata, node_id):
    """Resolve the cache scope one node execution publishes into."""
    if owner:
        if isinstance(owner, str) and owner.startswith("tab:"):
            return tab_node_scope(owner.removeprefix("tab:"), node_id)
        try:
            return str(UUID(owner))
        except (TypeError, ValueError) as exc:
            raise StorageError("INVALID_REQUEST", "Invalid node result scope",
                               diagnostic=FailureEvidence("resolve_scope", "source_path_invalid")) from exc
    workflow = metadata.get("workflow") if isinstance(metadata, dict) else None
    workflow_id = workflow.get("id") if isinstance(workflow, dict) else None
    return node_scope(workflow_id, node_id)


def selected_paths(folder, names, *, suffixes=None):
    """Resolve only direct files and report a disappearing selection before copying."""
    with extract_stage("resolve_selection"):
        root = Path(folder).resolve()
        paths = [root / name for name in names]
        if suffixes and any(p.suffix.lower() not in suffixes for p in paths):
            raise StorageError("INVALID_REQUEST", "Select a supported FITS image",
                               diagnostic=FailureEvidence("resolve_selection", "selection_requires_fits"))
        actual = {p.name for p in root.iterdir() if p.is_file()}
        missing = [p.name for p in paths if p.name not in actual or p.resolve().parent != root]
        if missing:
            raise StorageError("SOURCE_NOT_FOUND", f"Selected files missing: {missing}",
                               diagnostic=FailureEvidence("resolve_selection", "selected_files_missing",
                                                          {"missing_count": len(missing)}))
        if len({p.resolve() for p in paths}) != len(paths):
            raise StorageError("INVALID_REQUEST", "Selection refers to the same file more than once")
        return paths


def copy_collection(entries, destination, checkpoint, progress, *, results_root=None):
    """Stage one collection in the executor's private run, leaving publication to Core."""
    target = Path(destination)
    with extract_stage("copy"):
        lease, mapping = aggregate(entries, target.parent, checkpoint, progress, results_root=results_root)
        with lease:
            checkpoint()
            if {Path(item).name for _, item in mapping} != {item.name for item in Path(lease.name).iterdir()}:
                raise StorageError("OUTPUT_NOT_FOUND", "Incomplete staged collection")
            target.rmdir()
            Path(lease.name).rename(target)


def selection_names(selection, kind) -> tuple[str, ...]:
    """Decode widget data and reject nonlocal names before resolving a member."""
    try:
        names = [selection] if kind == "FileSelection" else json.loads(selection)
    except (TypeError, ValueError, RecursionError) as exc:
        raise StorageError("INVALID_REQUEST", "The file selection could not be read",
                           diagnostic=FailureEvidence("validate_selection", "selection_invalid")) from exc
    if not isinstance(names, list):
        raise StorageError("INVALID_REQUEST", "The file selection is not a list",
                           diagnostic=FailureEvidence("validate_selection", "selection_invalid"))
    if not names:
        raise StorageError("INVALID_REQUEST", "Select at least one file from the input folder",
                           diagnostic=FailureEvidence("validate_selection", "selection_empty"))
    if any(not isinstance(name, str) or name in {"", ".", ".."} or ":" in name or "/" in name or "\\" in name for name in names):
        raise StorageError("INVALID_REQUEST", "The selection contains an invalid file name",
                           diagnostic=FailureEvidence("validate_selection", "selection_invalid_name"))
    if len(set(names)) != len(names):
        raise StorageError("INVALID_REQUEST", "The selection repeats a file name",
                           diagnostic=FailureEvidence("validate_selection", "selection_duplicate"))
    return tuple(names)
