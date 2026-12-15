"""Host import planning, filesystem publication and import job recovery."""

from __future__ import annotations

from contextlib import ExitStack
import errno
import logging
import os
from pathlib import Path
from time import time
from typing import TYPE_CHECKING
from uuid import uuid4

from ...core.config import write_json_atomically
from ...core.errors import FailureEvidence, StorageError
from ...storage.config import load_storage_settings
from ...storage.initializer import marker_matches
from ...storage.import_planner import (
    check_destination, disk_name_key, managed_destination, validate_managed_path_length,
)
from ...storage.locations import TERMINAL
from ...storage.manager import fingerprint, publish_object, remove_stage, source_stat, stage_copy
from ...storage.operations import write_operation
from ...storage.paths import checked_path, ensure_local_volume, overlaps, safe_join_workspace, system_roots
from ...system import runlog
from ..catalog import queries as catalog_queries, rules as catalog_rules, service as catalog_service, writes as catalog_writes
from ..catalog.planning import check_frozen_train, preflight, require_classified_capture
from ..groups.writes import create_group
from ..library.managed_paths import managed_relative_key
from . import MAX_FILES, queries, writes
from .intake import PublishedFile, associate_project, register_file

if TYPE_CHECKING:
    from .schemas import AgentImportCatalog, ImportPreview, ImportSubmission

logger = logging.getLogger(__name__)
COUNTS = {"copied": 0, "skipped": 0, "failed": 0}
RETRYABLE_FAILURES = {"SOURCE_NOT_FOUND", "SOURCE_UNREADABLE", "FILE_COPY_FAILED", "COPY_VERIFY_FAILED"}
PUBLICATION_CONFLICTS = {"ASSET_NAME_CONFLICT", "REVISION_CONFLICT", "DUPLICATE_ASSET", "OBJECT_CONFLICT"}
COPY_FAILURE_REASONS = {
    "INVALID_STORAGE_PATH": "source_path_invalid",
    "SOURCE_NOT_AUTHORIZED": "authorize",
    "SOURCE_NOT_FOUND": "source_file_not_found",
    "SOURCE_UNREADABLE": "source_unreadable",
    "SOURCE_CHANGED": "source_changed",
    "COPY_VERIFY_FAILED": "copy_verification_failed",
}


def _os_error_code(exc: OSError) -> str:
    """Classify a filesystem failure during import follow-up work."""
    if exc.errno == errno.ENOSPC or getattr(exc, "winerror", 0) == 112:
        return "INSUFFICIENT_DISK_SPACE"
    if exc.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
        return "STORAGE_PATH_UNWRITABLE"
    return "INTERNAL_STORAGE_ERROR"


def _record_follow_up(operation_id, phase, stage, reason, code, receipt):
    """Keep one independent failure next to the committed import result."""
    runlog.record("operation.transition", "finished", outcome="failed", stage=stage,
                  reason_code=reason, error_code=code, failure_role="primary",
                  operation_id=operation_id, source="host.storage",
                  attrs={"operation_kind": "import", "operation_phase": phase,
                         "copied_count": receipt["copied"], "failed_count": receipt["failed"]})


class AssetImportService:
    def __init__(self, runtime):
        self.runtime = runtime
        self.registry = runtime.workspaces
        self.ops = runtime.operations
        self.db = runtime.db

    def import_catalog(self, sources, catalog: AgentImportCatalog, *, project=None, operation_id=None, origin="browser"):
        """Preview and submit one catalog operation against the current storage settings."""
        return self._submit_catalog({
            "sources": sources, "catalog": catalog.model_dump(exclude_unset=True), "allow_duplicate": True,
            "origin": origin,
            **({"project": project} if project is not None else {}),
        }, operation_id=operation_id)

    def import_node_result(self, path, catalog, *, project=None):
        """Allow only a published execution port inside the data root for node imports."""
        path = path.resolve()
        with ExitStack() as lease:
            reader = None
            if path.is_relative_to(self.runtime.root):
                store = self.runtime.node_results
                parts = path.relative_to(store.root).parts if path.is_relative_to(store.root) else ()
                if len(parts) < 6 or parts[2:4] != ("execution", "data"):
                    raise StorageError("SOURCE_NOT_AUTHORIZED", "Expected a published workflow result")
                lease.enter_context(store.read_execution(path))
                reader = lease
            key = str(uuid4())
            request = {"sources": [str(path)], "catalog": catalog.model_dump(exclude_unset=True),
                       "allow_duplicate": True, "idempotency_key": key,
                       **({"project": project} if project is not None else {})}
            operation = self._submit_manifest(request, short_task=True, operation_id=key,
                                              result_lease=reader, traversal="children")
            return {"operation_id": operation}

    def append_subframes(self, collection_id, sources, *, operation_id=None):
        return self._submit_catalog({"sources": sources, "append_collection_id": collection_id,
                                     "allow_duplicate": False}, operation_id=operation_id)

    def append_named_subframes(self, collection_name, sources, *, operation_id=None, origin="browser"):
        return self._submit_catalog({"sources": sources, "append_collection_name": collection_name,
                                     "origin": origin, "allow_duplicate": False}, operation_id=operation_id)

    def _submit_catalog(self, selection, *, operation_id):
        key = operation_id or str(uuid4())
        request = {**selection, "idempotency_key": key}
        operation_id = self._submit_manifest(request, short_task=True, operation_id=operation_id)
        return {"operation_id": operation_id, "task": "IMP-" + operation_id.replace("-", "")[:8].upper()}

    def catalog_status(self, task):
        operation_id = self.ops.resolve_catalog_task(task) if task.startswith("IMP-") else task
        operation = self.ops.get(operation_id, "import")
        if not (operation.request.get("catalog") or operation.request.get("append_collection_id")
                or operation.request.get("append_collection_name")):
            # Compaction keeps only the finished summary, so its short-task alias proves the task kind.
            if operation.phase not in TERMINAL or self.ops.catalog_task_reference(operation_id) is None:
                raise StorageError("OPERATION_NOT_FOUND",
                                   diagnostic=FailureEvidence("resolve_import_job", "lookup_missing"))
            return {**self.ops.status_from_row(operation), "compacted": True}
        if not isinstance(operation.plan.get("catalog"), dict) or not operation.plan["catalog"]:
            raise StorageError("RECOVERY_REQUIRED", "Import plan is missing catalog data",
                               diagnostic=FailureEvidence("resolve_import_job", "read_failed"))
        return self.ops.status_from_row(operation)

    def validate_selected_source_path(self, value):
        path = checked_path(value)
        path = checked_path(path.resolve())
        ensure_local_volume(path)
        if any(overlaps(path, root) for root in system_roots()):
            raise StorageError("SOURCE_NOT_AUTHORIZED")
        return path

    def _selection(self, payload, *, result_lease=None):
        sources = payload["sources"]
        settings = load_storage_settings(self.runtime.root)
        if "settings_revision" in payload and (
            payload["settings_revision"] != settings["revision"] or "workspace_id" in payload
        ):
            raise StorageError("REVISION_CONFLICT",
                               diagnostic=FailureEvidence("validate_import_sources", "revision_mismatch"))
        target = payload.get("workspace_id", settings["workspace"]["default_workspace_id"])
        paths = [str(self.validate_selected_source_path(path)) for path in sources] if "settings_revision" not in payload else sources
        for value in paths:
            if overlaps(Path(value), self.runtime.root) and result_lease is None:
                raise StorageError("SOURCE_NOT_AUTHORIZED")
        typed = None
        append_id = payload.get("append_collection_id")
        append_name = payload.get("append_collection_name")
        claims = []
        if append_id or append_name:
            with self.db.session(transaction="read") as session:
                group = (catalog_queries.collection_by_name(session, append_name) if append_name
                         else queries.require_collection(session, append_id))
                append_id = group.id
                typed = {"kind": "subframe_collection", "asset_type": "subframe_collection", "fields": catalog_rules.data(group), "master_ids": [],
                         "comparison": []}
                claims = queries.collection_directories(session, append_id)
            if not all((item := self.validate_selected_source_path(path)).is_file() or item.is_dir() for path in paths):
                raise StorageError("INVALID_SOURCES",
                                   diagnostic=FailureEvidence("validate_import_sources", "source_file_not_found"))
        elif "catalog" in payload:
            if "settings_revision" not in payload or "attributes" in payload:
                raise StorageError("INVALID_REQUEST")
            typed = preflight(self.runtime, payload["catalog"])
            grouped = typed["kind"] == "subframe_collection"
            selected = [self.validate_selected_source_path(path) for path in paths]
            if grouped:
                valid = all(source.is_file() or source.is_dir() for source in selected)
            else:
                valid = len(selected) == 1 and selected[0].is_file()
            if not valid:
                raise StorageError("INVALID_SOURCES",
                                   diagnostic=FailureEvidence("validate_import_sources", "source_path_invalid"))
        attrs = catalog_rules.import_attributes(typed) if typed else payload.get("attributes", {})
        require_classified_capture(attrs, typed)
        if payload.get("project") and not typed:
            raise StorageError("INVALID_REQUEST", "Project association requires a catalog resource")
        self.runtime.library.validate_import(attrs)
        managed_folder = None
        if append_id:
            if len(claims) != 1:
                raise StorageError("INVALID_SOURCES", "Expected an existing managed subframe folder",
                                   diagnostic=FailureEvidence("validate_import_sources", "state_conflict"))
            target = claims[0].workspace_id
            managed_folder = claims[0].relative_key
        return {"sources": paths, "workspace_id": target,
                "attributes": attrs,
                "allow_duplicate": payload.get("allow_duplicate", False),
                "settings_revision": payload.get("settings_revision"), "catalog": typed,
                "append_collection_id": append_id, "managed_folder": managed_folder,
                "project": payload.get("project")}

    def _files(self, plan, *, traversal="recursive"):
        result = []
        source_errors = {"INVALID_STORAGE_PATH", "SOURCE_NOT_AUTHORIZED", "SOURCE_NOT_FOUND", "SOURCE_UNREADABLE"}

        def scan_error(path, exc):
            if isinstance(exc, StorageError) and exc.code not in source_errors:
                raise exc
            code = exc.code if isinstance(exc, StorageError) else "SOURCE_NOT_FOUND" if isinstance(exc, FileNotFoundError) else "SOURCE_UNREADABLE"
            result.append({"source": str(path), "error": code})
            if len(result) > MAX_FILES:
                raise StorageError("TOO_MANY_FILES",
                                   diagnostic=FailureEvidence("validate_import_sources", "validate_input"))

        for value in plan["sources"]:
            try:
                root = self.validate_selected_source_path(value)
                candidates = self._walk(root, on_error=scan_error, traversal=traversal) if root.is_dir() else (root,)
                for file in candidates:
                    try:
                        source = self.validate_selected_source_path(file)
                        result.append({"id": str(uuid4()), "source": str(source), "stat": fingerprint(source_stat(source))})
                    except StorageError as exc:
                        scan_error(file, exc)
                    if len(result) > MAX_FILES:
                        raise StorageError("TOO_MANY_FILES",
                                           diagnostic=FailureEvidence("validate_import_sources", "validate_input"))
            except StorageError as exc:
                scan_error(value, exc)
            except OSError as exc:
                scan_error(value, exc)
        return result

    def _walk(self, root, *, on_error=None, traversal="recursive"):
        queue = [root]
        visited = 0
        while queue:
            directory = queue.pop()
            try:
                with os.scandir(checked_path(directory)) as entries:
                    for entry in entries:
                        visited += 1
                        if visited > 4 * MAX_FILES:
                            raise StorageError("TOO_MANY_FILES",
                                               diagnostic=FailureEvidence("validate_import_sources", "validate_input"))
                        path = checked_path(directory) / entry.name
                        try:
                            is_directory = entry.is_dir(follow_symlinks=False)
                        except OSError as exc:
                            if on_error is None:
                                raise
                            on_error(path, exc)
                            continue
                        if is_directory:
                            if traversal == "children":
                                continue
                            try:
                                queue.append(self.validate_selected_source_path(path))
                                continue
                            except StorageError as exc:
                                if on_error is None:
                                    raise
                                on_error(path, exc)
                                continue
                        yield path
            except (OSError, StorageError) as exc:
                if on_error is None or isinstance(exc, StorageError) and exc.code == "TOO_MANY_FILES":
                    raise
                on_error(directory, exc)

    def inspect_folder(self, value):
        root = self.validate_selected_source_path(value)
        if not root.is_dir():
            raise StorageError("INVALID_SOURCES",
                               diagnostic=FailureEvidence("validate_import_sources", "source_path_invalid"))
        names = []
        try:
            for file in self._walk(root):
                names.append(file.relative_to(root).as_posix())
                if len(names) > MAX_FILES:
                    raise StorageError("TOO_MANY_FILES",
                                       diagnostic=FailureEvidence("validate_import_sources", "validate_input"))
        except FileNotFoundError as exc:
            raise StorageError("SOURCE_NOT_FOUND",
                               diagnostic=FailureEvidence("validate_import_sources", "source_folder_missing")) from exc
        except OSError as exc:
            raise StorageError("SOURCE_UNREADABLE",
                               diagnostic=FailureEvidence("validate_import_sources", "source_unreadable")) from exc
        return sorted(names, key=lambda name: (name.casefold(), name))

    def preview(self, request: ImportPreview):
        return self._preview_manifest(request.model_dump(exclude_unset=True))

    def _preview_manifest(self, payload, *, result_lease=None, traversal="recursive"):
        plan = self._selection(payload, result_lease=result_lease)
        files = self._files(plan, traversal=traversal)
        total = sum(item["stat"][0] for item in files if "stat" in item)
        target = plan["workspace_id"]
        if not plan["append_collection_id"] and "workspace_id" not in payload:
            target = self.runtime.capacity.select_workspace(total)
            plan["workspace_id"] = target
        root = self.registry.require(target)
        checked = [dict(item) for item in files]
        self._assign_destinations({**plan, "files": checked}, root, preflight=True)
        for item, candidate in zip(files, checked, strict=True):
            if "error" in candidate:
                item["error"] = candidate["error"]
                item.pop("stat", None)
        total = sum(item["stat"][0] for item in files if "stat" in item)
        free = self.runtime.capacity.check(root, total)
        preview = {}
        if "settings_revision" in payload:
            preview_id = str(uuid4())
            with self.db.session(transaction="write") as session:
                writes.save_preview(session, preview_id, time(), payload, files, target, plan["catalog"])
            preview = {"preview_id": preview_id,
                       "errors": [{"entry": index, "code": item["error"]} for index, item in enumerate(files, 1)
                                  if "error" in item][:100]}
        return {**preview, "workspace_id": target,
                "file_count": len(files), "size_bytes": total, "free_bytes": free,
                "failed": sum("error" in item for item in files), "originals_retained": True,
                **({"calibration": plan["catalog"]["comparison"]} if plan["catalog"] else {})}

    def import_assets(self, request: ImportSubmission, *, short_task=False):
        return self._submit_manifest(request.model_dump(exclude_unset=True), short_task=short_task)

    def _submit_manifest(self, request, *, short_task=False, operation_id=None, result_lease=None, traversal="recursive"):
        key = request["idempotency_key"]
        with self.registry.lock():
            existing = self.ops.find("import", key, request)
            if existing is not None:
                operation = existing
                if short_task:
                    task = "IMP-" + operation.id.replace("-", "")[:8].upper()
                    try:
                        alias_id = self.ops.resolve_catalog_task(task)
                    except StorageError as exc:
                        if exc.code != "OPERATION_NOT_FOUND":
                            raise
                        raise StorageError("RECOVERY_REQUIRED", "Import task reference is missing",
                                           diagnostic=FailureEvidence("commit_import", "lookup_missing")) from exc
                    if alias_id != operation.id:
                        raise StorageError("RECOVERY_REQUIRED", "Import task reference points to another operation",
                                           diagnostic=FailureEvidence("commit_import", "state_conflict"))
            else:
                payload = request
                if short_task and "settings_revision" not in request:
                    selection = {k: v for k, v in request.items() if k != "idempotency_key"}
                    selection["settings_revision"] = load_storage_settings(self.runtime.root)["revision"]
                    preview = self._preview_manifest(selection, result_lease=result_lease, traversal=traversal)
                    payload = {**selection, "preview_id": preview["preview_id"], "idempotency_key": key}
                plan = self._selection(payload, result_lease=result_lease)
                if "settings_revision" in payload:
                    preview_id = payload.get("preview_id")
                    if preview_id is None:
                        raise StorageError("INVALID_REQUEST",
                                           diagnostic=FailureEvidence("commit_import", "validate_input"))
                    with self.db.session() as session:
                        preview = queries.preview_data(session, preview_id)
                        if (preview is None or preview["expires"] < time()
                                or preview["payload"] != {k: v for k, v in payload.items()
                                                               if k not in ("preview_id", "idempotency_key")}):
                            raise StorageError("PREVIEW_EXPIRED",
                                               diagnostic=FailureEvidence("commit_import", "state_conflict"))
                        plan["files"] = [{**item, "id": str(uuid4())} if "stat" in item else item
                                         for item in preview["files"]]
                        if typed := plan["catalog"]:
                            previous = preview["catalog"]
                            if (previous is None or
                                    {key: value for key, value in typed.items() if key != "comparison"} !=
                                    {key: value for key, value in previous.items() if key != "comparison"}):
                                raise StorageError("REVISION_CONFLICT",
                                                   diagnostic=FailureEvidence("commit_import", "revision_mismatch"))
                            plan["allow_duplicate"] = True
                        if "workspace_id" not in payload:
                            plan["workspace_id"] = preview["workspace_id"]
                    if not any("stat" in item for item in plan["files"]):
                        raise StorageError("INVALID_SOURCES",
                                           diagnostic=FailureEvidence("commit_import", "source_file_not_found"))
                attrs = plan["attributes"]
                if attrs.get("role") == "raw" and attrs.get("file_kind") != "video":
                    plan["group_id"] = plan.get("append_collection_id") or str(uuid4())
                if "files" not in plan and not plan["append_collection_id"] and "workspace_id" not in payload:
                    plan["files"] = self._files(plan)
                    total = sum(item["stat"][0] for item in plan["files"] if "stat" in item)
                    plan["workspace_id"] = self.runtime.capacity.select_workspace(total)
                root = self.registry.require(plan["workspace_id"])
                if "files" in plan:
                    total = sum(item["stat"][0] for item in plan["files"] if "stat" in item)
                    self.runtime.capacity.check(root, total)
                operation = self.ops.create("import", key, request, plan, short_task=short_task, operation_id=operation_id)
                if result_lease is not None:
                    self.ops.retain_node_result(operation.id, result_lease)
        try:
            self.ops.submit(operation.id)
        except RuntimeError as exc:
            logger.exception("Could not schedule import operation %s", operation.id)
            try:
                self.ops.advance(operation.id, error="IMPORT_SCHEDULING_FAILED")
            except Exception:
                logger.exception("Could not record scheduling failure for import operation %s", operation.id)
            details = {"operation_id": operation.id}
            if short_task:
                details["task"] = "IMP-" + operation.id.replace("-", "")[:8].upper()
            raise StorageError("IMPORT_SCHEDULING_FAILED", "Import recorded but could not be scheduled", details=details,
                               diagnostic=FailureEvidence("submit_import", "write_failed")) from exc
        return operation.id

    @staticmethod
    def retryable(operation):
        if operation.phase not in {"completed", "failed", "cancelled"} or operation.receipt.get("cleanup_pending"):
            return []
        items = operation.plan.get("files", ())
        receipt = operation.receipt
        processed = receipt.get("processed", 0)
        failed = set(receipt.get("_failed_entries", ()))
        return [{**item, "_log_index": item.get("_log_index", index)} for index, item in enumerate(items, 1)
                if (index in failed or index > processed) and "stat" in item]

    def retry_remaining(self, operation_id):
        with self.registry.lock():
            original = self.ops.get(operation_id, "import")
            key = f"retry-remaining:{operation_id}"
            payload = {"retry_remaining": operation_id, "idempotency_key": key}
            operation = self.ops.find("import", key, payload)
            if operation is None:
                files = self.retryable(original)
                if not files:
                    raise StorageError("NO_RETRYABLE_FILES",
                                       diagnostic=FailureEvidence("plan_import_retry", "state_conflict"))
                revision = original.plan.get("settings_revision")
                settings = load_storage_settings(self.runtime.root)
                if revision is not None and settings["revision"] != revision:
                    raise StorageError("REVISION_CONFLICT",
                                       diagnostic=FailureEvidence("plan_import_retry", "revision_mismatch"))
                self.registry.require(original.plan["workspace_id"])
                plan = {**original.plan, "files": files}
                operation = self.ops.create("import", key, payload, plan)
        self.ops.submit(operation.id)
        runlog.record("operation.attempt", "finished", outcome="accepted", stage="request_import_retry",
                      operation_id=operation_id, source="host.storage",
                      attrs={"operation_kind": "import", "action": "retry_remaining", "new_operation_id": operation.id})
        return operation.id

    def run(self, operation):
        plan = operation.plan
        workspace = plan["workspace_id"]
        checkpoint = lambda: self.ops.checkpoint(operation.id)
        root = self.registry.require(workspace)
        with self.runtime.direct_imports.writers.claim(root, checkpoint=checkpoint):
            with self.registry.lease(workspace, checkpoint=checkpoint):
                if self.registry.require(workspace) != root:
                    raise StorageError("WORKSPACE_IDENTITY_MISMATCH",
                                       diagnostic=FailureEvidence("stage_import_copy", "state_conflict"))
                self._run_files(operation, plan, root)

    def _run_files(self, operation, plan, root):
        operation_id = operation.id
        if "files" not in plan:
            self.ops.checkpoint(operation_id)
            plan = {**plan, "files": self._files(plan)}
        if operation.phase == "queued" or "files" not in operation.plan:
            plan = self._assign_destinations(plan, root)
            self.ops.advance(operation_id, phase="preparing", plan=plan, error=None)
        receipt = operation.receipt or {**COUNTS, "processed": 0, "total": len(plan["files"]), "errors": []}
        items = plan["files"][receipt["processed"]:]
        required = sum(item["stat"][0] for item in items if "stat" in item)
        physical = required - receipt.get("_staged", [0])[0]
        try:
            context = self.runtime.capacity.reserve(root, physical, managed=required)
            with context as reservation:
                self._process_files(operation, plan, root, receipt, items, reservation)
        except StorageError as exc:
            if exc.code in {"INSUFFICIENT_DISK_SPACE", "VOLUME_QUOTA_EXCEEDED", "WORKSPACE_QUOTA_EXCEEDED"}:
                latest = self.ops.get(operation_id)
                self.ops.advance(operation_id, receipt={**latest.receipt, "required_bytes": required})
            raise

    def _assign_destinations(self, plan, root, *, preflight=False):
        # Freeze destination keys and original order before the first publication.
        # A retry of a subset must retain the first operation's collision decisions.
        seen = set()
        first_name = plan.get("group_first_name")
        typed = plan.get("catalog")
        source = Path(plan["sources"][0]) if len(plan["sources"]) == 1 else None
        group_name = source.name if source and source.is_dir() else None
        for index, item in enumerate(plan["files"]):
            if "stat" not in item or "relative_key" in item:
                continue
            name = Path(item["source"]).name
            material_name = name
            if typed:
                material_name = typed["fields"]["name"]
            elif plan["attributes"].get("role") == "raw" and plan["attributes"].get("file_kind") != "video":
                material_name = group_name or first_name or name
            try:
                key = managed_relative_key(name, plan["attributes"], material_name)
                if plan.get("managed_folder"):
                    key = f'{plan["managed_folder"]}/{name}'
                destination = managed_destination(root, key)
                if disk_name_key(key) in seen:
                    raise StorageError("OBJECT_CONFLICT")
                if preflight and destination.parent.exists():
                    with self.db.session() as session:
                        owned = queries.group_owns_directory(session, plan["workspace_id"], plan.get("append_collection_id"), key)
                    check_destination(destination, allow_directory=owned)
                elif preflight:
                    check_destination(destination)
            except StorageError as exc:
                if exc.code not in {"INVALID_MANAGED_NAME", "MANAGED_PATH_TOO_LONG", "OBJECT_CONFLICT"}:
                    raise
                item["error"] = exc.code
                item.pop("stat")
                continue
            if first_name is None:
                first_name = name
            seen.add(disk_name_key(key))
            item.update(relative_key=key, import_index=index)
        return {**plan, "group_first_name": first_name}

    @staticmethod
    def _destination_key(item):
        return item["relative_key"]

    def _process_files(self, operation, plan, root, receipt, items, reservation):
        operation_id = operation.id
        if operation.phase != "publishing":
            self.ops.advance(operation_id, phase="importing")
        # File staging names and operation IDs are both UUIDs.
        validate_managed_path_length(root, f".staging/{operation_id}/{operation_id}.part")
        staging = safe_join_workspace(root, f".staging/{operation_id}")
        ownership = {"instance_id": self.registry.instance_id, "operation_id": operation_id}
        staging.mkdir(exist_ok=True)
        owner = checked_path(staging / ".operation.json")
        if not owner.exists() and not any(staging.iterdir()):
            write_json_atomically(owner, ownership)
        if not marker_matches(staging, ".operation.json", ownership):
            raise StorageError("RECOVERY_REQUIRED",
                               diagnostic=FailureEvidence("clear_staging", "state_conflict"))
        for item in items:
            current = self.ops.get(operation_id)
            if current.phase != "publishing" and current.cancel_requested:
                break
            if "error" in item:
                error = StorageError(item["error"], diagnostic=FailureEvidence("plan_import_item", "batch_item_rejected"))
                receipt = self._record(operation_id, receipt, "failed", error, log_index=item.get("_log_index"))
            else:
                if current.phase != "publishing":
                    self.runtime.capacity.recheck(reservation, root, item["stat"][0], item["stat"][0])
                receipt = self.import_copy(operation_id, root, staging, item, plan, receipt, current, reservation)
                if current.phase != "publishing":
                    self.runtime.capacity.materialized(reservation, item["stat"][0])
                self.runtime.capacity.committed(reservation, item["stat"][0])
        if receipt["processed"] != receipt["total"]:
            phase, error = "cancelled", "OPERATION_CANCELLED"
        elif receipt["failed"] and receipt["failed"] == receipt["total"]:
            phase, error = "failed", receipt["errors"][0]["code"]
        else:
            phase, error = "completed", None
        if phase == "completed" and (typed := plan.get("catalog")) and plan.get("group_id"):
            with self.db.session(transaction="write") as session:
                row = queries.collection(session, plan["group_id"])
                if row is None and receipt["copied"]:
                    raise StorageError("RECOVERY_REQUIRED", "Imported subframe collection is missing",
                                       diagnostic=FailureEvidence("commit_import", "lookup_missing"))
                if row:
                    receipt = {**receipt, "collection_id": row.id,
                               "binding_error": catalog_service.finish_bindings(session, row, typed)}
        if (typed := plan.get("catalog")) and receipt["copied"]:
            ident = plan.get("group_id") or plan["files"][0]["id"]
            receipt = {**receipt, "catalog_id": ident,
                       "asset_type": typed["asset_type"],
                       "catalog_name": typed["fields"]["name"]}
        self.ops.advance(operation_id, phase=phase, receipt=receipt, error=error)
        # Tidy the staging area after the committed result is durable so a
        # cleanup failure never turns a completed import into a failed one.
        try:
            self._clear_staging(staging, owner, plan)
        except (OSError, StorageError) as exc:
            code = exc.code if isinstance(exc, StorageError) else _os_error_code(exc)
            self.ops.advance(operation_id, receipt={**receipt, "cleanup_pending": True})
            _record_follow_up(operation_id, phase, "clear_staging", "temporary_cleanup_failed", code, receipt)

    @staticmethod
    def _clear_staging(staging, owner, plan):
        for item in plan["files"]:
            if "id" in item:
                remove_stage(safe_join_workspace(staging, item["id"] + ".part"))
        if set(staging.iterdir()) == {owner}:
            checked_path(owner).unlink()
            staging.rmdir()

    def recover_interrupted(self, operation):
        plan = operation.plan
        workspace = plan["workspace_id"]
        if workspace and "files" in plan:
            with self.registry.lease(workspace):
                root = self.registry.require(workspace)
                staging = safe_join_workspace(root, f".staging/{operation.id}")
                ownership = {"instance_id": self.registry.instance_id, "operation_id": operation.id}
                if staging.exists() and not marker_matches(staging, ".operation.json", ownership):
                    raise StorageError("RECOVERY_REQUIRED",
                                       diagnostic=FailureEvidence("recover_import", "state_conflict"))
                if staged := operation.receipt.get("_staged"):
                    item = plan["files"][operation.receipt["processed"]]
                    with self.db.session() as session:
                        registered = queries.asset_registered(session, item["id"])
                    if not registered:
                        key = self._destination_key(item)
                        destination = safe_join_workspace(root, key)
                        if destination.exists():
                            info = fingerprint(source_stat(destination))
                            if [*info[:2], *info[3:]] != [*staged[:2], *staged[3:]]:
                                raise StorageError("RECOVERY_REQUIRED",
                                                   diagnostic=FailureEvidence("recover_import", "source_changed"))
                            destination.unlink()
                        if destination.parent.is_dir() and not any(destination.parent.iterdir()):
                            destination.parent.rmdir()
                if staging.exists():
                    self._clear_staging(staging, staging / ".operation.json", plan)
        receipt = {key: value for key, value in operation.receipt.items() if key not in {"_staged", "cleanup_pending"}}
        self.ops.advance(operation.id, phase="cancelled", error="IMPORT_SESSION_ENDED", receipt=receipt)

    def _record(self, operation_id, receipt, outcome, error: StorageError | None = None, *, session=None, log_index=None):
        next_receipt = {**receipt, "processed": receipt["processed"] + 1, outcome: receipt[outcome] + 1}
        if error is not None and error.code in RETRYABLE_FAILURES:
            next_receipt["_failed_entries"] = [*receipt.get("_failed_entries", ()), next_receipt["processed"]]
        if error is not None:
            entry = next_receipt["processed"]
            evidence = runlog.record_item_failure(error, "stage_import_copy",
                                                  COPY_FAILURE_REASONS.get(error.code, "file_copy_failed"),
                                                  index=log_index or entry, operation_id=operation_id)
            if len(receipt["errors"]) < 100:
                next_receipt["errors"] = [*receipt["errors"], {"entry": entry, **evidence}]
        if session is None:
            self.ops.advance(operation_id, receipt=next_receipt, phase="importing", error=None)
        else:
            write_operation(session, operation_id, phase="importing", receipt=next_receipt, error=None)
        return next_receipt

    def _asset(self, session, item, plan, *, workspace_id, relative_key, published_stat):
        group_record = None
        frame_index = item.get("import_index", 0)
        if group_id := plan.get("group_id"):
            if plan.get("append_collection_id"):
                frame_index = queries.next_frame_index(session, group_id)
                group = queries.require_collection(session, group_id)
                writes.advance_collection(session, group)
            group_record = create_group(session, group_id, plan["group_first_name"],
                                        name=plan["catalog"]["fields"]["name"] if plan.get("catalog") else None)
        size, mtime, *_ = published_stat
        file = PublishedFile(item["id"], Path(item["source"]).name, size, mtime, workspace_id, relative_key)
        register_file(session, self.runtime.library, file, plan.get("attributes", {}),
                      catalog=plan.get("catalog"), group=group_record, index=frame_index)

    def import_copy(self, operation_id, root, staging, item, plan, receipt, current, reservation):
        workspace = plan["workspace_id"]
        relative = self._destination_key(item)
        destination = safe_join_workspace(root, relative)
        temporary = safe_join_workspace(staging, item["id"] + ".part")
        if current.phase != "publishing":
            try:
                remove_stage(temporary)
                source = self.validate_selected_source_path(item["source"])
                stage_copy(source, temporary, item["stat"], lambda: self.ops.checkpoint(operation_id))
                os.utime(temporary, ns=(temporary.stat().st_atime_ns, item["stat"][1]))
                if self.registry.require(workspace) != root:
                    raise StorageError("WORKSPACE_IDENTITY_MISMATCH",
                                       diagnostic=FailureEvidence("stage_import_copy", "state_conflict"))
                self.ops.checkpoint(operation_id)
            except StorageError as exc:
                remove_stage(temporary)
                if exc.code == "OPERATION_CANCELLED":
                    return receipt
                if exc.code not in {"INVALID_STORAGE_PATH", "SOURCE_NOT_AUTHORIZED", "SOURCE_NOT_FOUND", "SOURCE_UNREADABLE",
                                    "SOURCE_CHANGED", "FILE_COPY_FAILED", "COPY_VERIFY_FAILED"}:
                    raise
                return self._record(operation_id, receipt, "failed", exc, log_index=item.get("_log_index"))
            try:
                with self.db.session() as session:
                    owned = queries.group_owns_directory(session, workspace, plan.get("group_id"), relative)
                check_destination(destination, allow_directory=owned)
            except StorageError as exc:
                remove_stage(temporary)
                if exc.code != "OBJECT_CONFLICT":
                    raise
                return self._record(operation_id, receipt, "failed", StorageError(
                    exc.code, diagnostic=exc.diagnostic or FailureEvidence("check_import_destination", "state_conflict")),
                    log_index=item.get("_log_index"))
            receipt = {**receipt, "_staged": fingerprint(source_stat(temporary))}
            self.ops.advance(operation_id, phase="publishing", receipt=receipt, error=None)
        expected = receipt["_staged"]
        with self.runtime.capacity.lock, self.db.session(transaction="write") as session:
            self.runtime.capacity.recheck(reservation, root, 0, item["stat"][0])
            staged = temporary.exists()
            typed = plan.get("catalog")
            resource_id = plan.get("group_id") or item["id"]
            try:
                if typed:
                    group = queries.collection(session, plan["group_id"]) if plan.get("group_id") else None
                    if group is None:
                        check_frozen_train(session, typed["fields"])
                    if (plan.get("append_collection_id") and group is None
                            or group is not None and group.name != typed["fields"]["name"]):
                        raise StorageError("REVISION_CONFLICT",
                                           diagnostic=FailureEvidence("commit_import", "revision_mismatch"))
                    catalog_queries.check_name(session, typed["fields"]["name"], resource_id)
                if staged:
                    owned = queries.group_owns_directory(session, workspace, plan.get("group_id"), relative)
                    check_destination(destination, allow_directory=owned)
            except StorageError as exc:
                if not staged or exc.code not in PUBLICATION_CONFLICTS:
                    raise
                clean_receipt = {key: value for key, value in receipt.items() if key != "_staged"}
                return self._record(operation_id, clean_receipt, "failed", StorageError(
                    exc.code, diagnostic=exc.diagnostic or FailureEvidence("commit_import", "state_conflict")),
                    session=session, log_index=item.get("_log_index"))
            if typed:
                catalog_writes.reserve_name(session, typed["fields"]["name"], resource_id)
            if staged:
                if fingerprint(source_stat(temporary)) != expected:
                    raise StorageError("COPY_VERIFY_FAILED",
                                       diagnostic=FailureEvidence("commit_import", "copy_verification_failed"))
                if self.registry.require(workspace) != root:
                    raise StorageError("WORKSPACE_IDENTITY_MISMATCH",
                                       diagnostic=FailureEvidence("commit_import", "state_conflict"))
                destination.parent.mkdir(parents=True, exist_ok=True)
                publish_object(temporary, destination)
            verified = fingerprint(source_stat(destination))
            if [verified[0], verified[1], *verified[3:]] != [expected[0], expected[1], *expected[3:]]:
                raise StorageError("COPY_VERIFY_FAILED",
                                   diagnostic=FailureEvidence("commit_import", "copy_verification_failed"))
            receipt = {key: value for key, value in receipt.items() if key != "_staged"}
            self._asset(session, item, plan, workspace_id=workspace, relative_key=relative, published_stat=verified)
            if plan.get("project") and not ({"project_reference", "project_error"} & receipt.keys()):
                receipt.update(associate_project(session, plan["project"], typed, resource_id))
            return self._record(operation_id, {**receipt, "verification": "size_and_stat"}, "copied", session=session)

