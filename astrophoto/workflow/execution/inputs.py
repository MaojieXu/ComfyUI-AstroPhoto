"""Resolve input files and publish workflow-scoped file collections."""

import json
import stat
from contextlib import ExitStack, nullcontext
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
    with extract_stage("resolve_source"):
        try:
            folder = canonicalize_root(folder_path)
        except NotADirectoryError as exc:
            raise StorageError("INVALID_STORAGE_PATH", diagnostic=FailureEvidence(
                "resolve_source", "source_path_not_folder",
            )) from exc
        except StorageError as exc:
            if exc.code == "INVALID_STORAGE_PATH":
                try:
                    info = checked_path(folder_path).stat()
                except (OSError, StorageError):
                    pass
                else:
                    if not stat.S_ISDIR(info.st_mode):
                        raise StorageError(exc.code, diagnostic=FailureEvidence(
                            "resolve_source", "source_path_not_folder",
                        )) from exc
            raise
        try:
            info = folder.stat()
        except FileNotFoundError as exc:
            raise StorageError("SOURCE_NOT_FOUND", diagnostic=FailureEvidence(
                "resolve_source", "source_folder_missing",
            )) from exc
        if not stat.S_ISDIR(info.st_mode):
            raise StorageError("INVALID_STORAGE_PATH", diagnostic=FailureEvidence(
                "resolve_source", "source_path_not_folder",
            ))
    with extract_stage("validate_selection"):
        entries = [folder / name for name in _selection_names(selection)]
    missing = 0
    with extract_stage("resolve_selection"):
        for path in entries:
            checkpoint()
            try:
                source_stat(path)
            except StorageError as exc:
                if exc.code != "SOURCE_NOT_FOUND":
                    raise
                missing += 1
    if missing:
        raise StorageError("SOURCE_NOT_FOUND", f"{missing} selected file(s) are no longer in the folder",
                           diagnostic=FailureEvidence("resolve_selection", "selected_files_missing",
                                                      {"missing_count": missing}))
    directory, names = _publish_collection(storage, entries, owner, checkpoint, progress, stage=extract_stage)
    return directory, directory / names[0] if len(names) == 1 else None


def _selection_names(selection) -> list[str]:
    try:
        names = json.loads(selection)
    except (TypeError, ValueError, RecursionError) as exc:
        raise StorageError("INVALID_REQUEST", "The file selection could not be read",
                           diagnostic=FailureEvidence("validate_selection", "selection_invalid")) from exc
    if not isinstance(names, list):
        raise StorageError("INVALID_REQUEST", "The file selection is not a list",
                           diagnostic=FailureEvidence("validate_selection", "selection_invalid"))
    if not names:
        raise StorageError("INVALID_REQUEST", "Select at least one file from the input folder",
                           diagnostic=FailureEvidence("validate_selection", "selection_empty"))
    if any(not isinstance(name, str) or name in {"", ".", ".."} or "/" in name or "\\" in name for name in names):
        raise StorageError("INVALID_REQUEST", "The selection contains an invalid file name",
                           diagnostic=FailureEvidence("validate_selection", "selection_invalid_name"))
    if len(set(names)) != len(names):
        raise StorageError("INVALID_REQUEST", "The selection repeats a file name",
                           diagnostic=FailureEvidence("validate_selection", "selection_duplicate"))
    return names


def _publish_collection(storage, entries, owner, checkpoint, progress, *, stage=nullcontext):
    def check_cancelled(phase="copy"):
        checkpoint()
        if storage.closing.is_set():
            raise StorageError("OPERATION_CANCELLED", "Storage is closing",
                               diagnostic=(FailureEvidence("copy", "operation_cancelled") if stage is nullcontext
                                           else FailureEvidence(phase, "storage_closing")))

    with stage("finalize_outputs"), ExitStack() as resources:
        with stage("prepare_outputs"):
            scope = storage.node_results.for_scope(owner)
            resources.enter_context(storage.formal_processing)
            work = Path(resources.enter_context(scope.prepare()))
            output = scope.output(work, "folder_path")
            output.parent.mkdir(parents=True, exist_ok=True)
        with stage("copy"):
            try:
                lease, mapping = aggregate(entries, output.parent, check_cancelled, progress)
            except StorageError as exc:
                raise _copy_failure(exc) from exc
        resources.enter_context(lease)
        with stage("publish_outputs"):
            _publish_output(scope, work, output, lease, lambda: check_cancelled("publish_outputs"))
    with stage("read_outputs"):
        return scope.output(scope.root, "folder_path"), [Path(target).name for _, target in mapping]


def _publish_output(scope, work, output, lease, checkpoint):
    try:
        Path(lease.name).rename(output)
    except OSError as exc:
        raise StorageError("FILE_COPY_FAILED", "The collected folder could not be published",
                           diagnostic=FailureEvidence("publish_outputs", "publish_outputs")) from exc
    checkpoint()
    try:
        scope.publish(work, folders=(output,))
    except StorageError as exc:
        if exc.diagnostic is not None:
            raise
        raise StorageError(exc.code, "The collected folder could not be published",
                           details=exc.details,
                           diagnostic=FailureEvidence("publish_outputs", "publish_outputs")) from exc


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
