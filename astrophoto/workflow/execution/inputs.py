"""Resolve input files and publish workflow-scoped file collections."""

import json
from pathlib import Path
from uuid import UUID

from ...core.errors import FailureEvidence, StorageError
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
        path = canonicalize_root(source)
    except StorageError as exc:
        raise StorageError(exc.code, "The folder path is not a usable local path",
                           details=exc.details,
                           diagnostic=FailureEvidence("resolve_source", "source_path_invalid")) from exc
    if not path.is_dir():
        raise StorageError("SOURCE_NOT_FOUND", "The selected folder is missing or is not a directory",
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


def collect_files(storage, entries, owner, checkpoint, progress):
    """Publish one collected folder and return where it lives."""
    if any(not isinstance(path, str) or not path for path in entries):
        raise StorageError("INVALID_STORAGE_PATH", "Connect a file or folder path",
                           diagnostic=FailureEvidence("expand_inputs", "source_path_invalid"))
    directory, _ = _publish_collection(storage, entries, owner, checkpoint, progress)
    return directory


def extract_files(storage, folder_path, selection, owner, checkpoint, progress):
    """Publish the selected files and return the folder and single-file paths."""
    folder = canonicalize_root(folder_path)
    try:
        names = json.loads(selection)
    except (TypeError, ValueError) as exc:
        raise StorageError("INVALID_REQUEST", "Select files from the input folder",
                           diagnostic=FailureEvidence("validate_selection", "selection_invalid")) from exc
    if not isinstance(names, list) or not names:
        raise StorageError("INVALID_REQUEST", "Select at least one file from the input folder",
                           diagnostic=FailureEvidence("validate_selection", "selection_empty"))
    if any(not isinstance(name, str) or not name or Path(name).name != name for name in names):
        raise StorageError("INVALID_REQUEST", "The selection contains an invalid file name",
                           diagnostic=FailureEvidence("validate_selection", "selection_invalid"))
    if len(set(names)) != len(names):
        raise StorageError("INVALID_REQUEST", "The selection repeats a file name",
                           diagnostic=FailureEvidence("validate_selection", "selection_duplicate"))
    entries = [folder / name for name in names]
    missing = [path.name for path in entries if not path.is_file()]
    if missing:
        raise StorageError("SOURCE_NOT_FOUND", f"{len(missing)} selected file(s) are no longer in the folder",
                           details={"files": missing[:10]},
                           diagnostic=FailureEvidence("resolve_selection", "selected_files_missing",
                                                      {"missing_count": len(missing)}))
    directory, names = _publish_collection(storage, entries, owner, checkpoint, progress)
    return directory, directory / names[0] if len(names) == 1 else None


def _publish_collection(storage, entries, owner, checkpoint, progress):
    def check_cancelled():
        checkpoint()
        if storage.closing.is_set():
            raise StorageError("OPERATION_CANCELLED", "Storage is closing",
                               diagnostic=FailureEvidence("copy", "operation_cancelled"))

    scope = storage.node_results.for_scope(owner)
    with storage.formal_processing, scope.prepare() as temporary:
        work = Path(temporary)
        output = scope.output(work, "folder_path")
        output.parent.mkdir(parents=True, exist_ok=True)
        try:
            lease, mapping = aggregate(entries, output.parent, check_cancelled, progress)
        except StorageError as exc:
            raise _copy_failure(exc) from exc
        with lease:
            try:
                Path(lease.name).rename(output)
            except OSError as exc:
                raise StorageError("FILE_COPY_FAILED", "The collected folder could not be published",
                                   diagnostic=FailureEvidence("publish_outputs", "publish_outputs")) from exc
            check_cancelled()
            try:
                scope.publish(work, folders=(output,))
            except StorageError as exc:
                raise StorageError(exc.code, "The collected folder could not be published",
                                   details=exc.details,
                                   diagnostic=FailureEvidence("publish_outputs", "publish_outputs")) from exc
    return scope.output(scope.root, "folder_path"), [Path(target).name for _, target in mapping]


_COPY_REASONS = {
    "SOURCE_CHANGED": "source_changed",
    "INSUFFICIENT_DISK_SPACE": "insufficient_disk_space",
    "FILE_COPY_FAILED": "file_copy_failed",
    "SOURCE_NOT_FOUND": "no_input_files",
    "SOURCE_UNREADABLE": "source_unreadable",
    "OPERATION_CANCELLED": "operation_cancelled",
    "STORAGE_PATH_UNWRITABLE": "source_path_invalid",
}


def _copy_failure(exc: StorageError) -> StorageError:
    """Attach the copy stage and confirmed reason to a shared copy failure."""
    if exc.diagnostic is not None:
        return exc
    reason = _COPY_REASONS.get(exc.code, "file_copy_failed")
    return StorageError(exc.code, str(exc), details=exc.details,
                        diagnostic=FailureEvidence("copy", reason))
