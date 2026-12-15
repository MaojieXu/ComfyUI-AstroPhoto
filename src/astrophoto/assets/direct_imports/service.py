"""Coordinate direct-import leases, durable checkpoints and file publication."""
from __future__ import annotations

import errno
import logging
import os
from collections import Counter
from contextlib import ExitStack, contextmanager
from threading import Condition, Event
from time import time, time_ns
from typing import TYPE_CHECKING
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from ...core.config import sync_directory
from ...core.errors import FailureEvidence, StorageError
from ...storage.config import load_storage_settings
from ...storage.import_planner import (
    PhysicalWriters, check_destination, disk_name_key, managed_destination, plan_import,
    validate_managed_path_length,
)
from ...storage.manager import publish_object, remove_stage, source_stat
from ...storage.paths import safe_join_workspace
from ...storage.workspace_state import UNAVAILABLE_OR_MISSING
from ...system import runlog
from ..catalog import planning, rules
from ..catalog import service as catalog_service
from ..catalog import writes as catalog_writes
from ..groups.writes import create_group
from ..imports.intake import PublishedFile, associate_project, register_file
from ..imports.queries import group_owns_directory
from ..imports.schemas import ImportCatalog
from ..library.managed_paths import managed_relative_key
from . import queries, writes

if TYPE_CHECKING:
    from .schemas import PreviewRequest


REJECTED_PUBLICATION = {
    "OBJECT_CONFLICT", "COPY_VERIFY_FAILED", "INSUFFICIENT_DISK_SPACE",
    "WORKSPACE_QUOTA_EXCEEDED", "VOLUME_QUOTA_EXCEEDED", "INVALID_STORAGE_PATH",
    "LIBRARY_RECORD_NOT_FOUND", "INVALID_LIBRARY_REFERENCE", "INVALID_CALIBRATION_MASTER", "ASSET_NOT_FOUND",
    "REVISION_CONFLICT",
}
RECOVERY_DEFERRED = REJECTED_PUBLICATION | UNAVAILABLE_OR_MISSING
logger = logging.getLogger(__name__)
_CATALOG_INPUT = TypeAdapter(ImportCatalog)


def _recheck_saved_catalog(session, plan):
    """Validate the saved request, then compare its frozen fields to today's resource records."""
    if "catalog" not in plan or "catalog_request" not in plan:
        raise StorageError("RECOVERY_REQUIRED", "Missing direct import catalog data",
                           diagnostic=FailureEvidence("recheck_import_plan", "read_failed"))
    frozen, raw = plan["catalog"], plan["catalog_request"]
    if frozen is None and raw is None:
        return None
    if not isinstance(frozen, dict) or not isinstance(frozen.get("fields"), dict) or not isinstance(frozen.get("comparison"), list):
        raise StorageError("RECOVERY_REQUIRED", "Invalid direct import catalog plan",
                           diagnostic=FailureEvidence("recheck_import_plan", "read_failed"))
    try:
        request = _CATALOG_INPUT.validate_python(raw)
    except (ValidationError, StorageError) as exc:
        raise StorageError("RECOVERY_REQUIRED", "Invalid saved direct import catalog request",
                           diagnostic=FailureEvidence("recheck_import_plan", "read_failed")) from exc
    current = planning.prepare(session, request.model_dump(mode="json", exclude_unset=True))
    saved = {key: value for key, value in frozen.items() if key != "comparison"}
    if saved.keys() != current.keys() or saved["fields"].keys() != current["fields"].keys():
        raise StorageError("RECOVERY_REQUIRED", "Incomplete direct import catalog plan",
                           diagnostic=FailureEvidence("recheck_import_plan", "read_failed"))
    if saved != current:
        raise StorageError("REVISION_CONFLICT",
                           diagnostic=FailureEvidence("recheck_import_plan", "revision_mismatch"))
    return frozen


def active(job):
    if job.data["phase"] != "importing" or job.data.get("cancel_requested"):
        raise StorageError("OPERATION_CANCELLED",
                           diagnostic=FailureEvidence("claim_import_upload", "state_conflict"))


def allocation(files, targets):
    by_workspace = {}
    for file, target in zip(files, targets, strict=True):
        counts = by_workspace.setdefault(target["workspace_id"], {**target, "file_count": 0, "size_bytes": 0})
        counts["file_count"] += 1
        counts["size_bytes"] += file["size_bytes"]
    return list(by_workspace.values())


def identity(path):
    info = source_stat(path)
    if info.st_nlink != 1:
        raise StorageError("OBJECT_CONFLICT",
                           diagnostic=FailureEvidence("verify_import_staging", "state_conflict"))
    return [info.st_size, info.st_mtime_ns, info.st_dev, info.st_ino]


class DirectImportService:
    def __init__(self, runtime):
        self.runtime = runtime
        self.db = runtime.db
        self.registry = runtime.workspaces
        self.writers = PhysicalWriters()
        self._active = {}
        self._guard = Condition()

    def close(self):
        with self._guard:
            for _, cancelled in self._active.values():
                cancelled.set()
            self._guard.wait_for(lambda: not self._active)

    def transfer_cancelled(self, entry_id):
        with self._guard:
            transfer = self._active.get(entry_id)
            return transfer is not None and transfer[1].is_set()

    def active_job_ids(self):
        with self._guard:
            return {job_id for job_id, _ in self._active.values()}

    def recover(self):
        """Reconcile durable write intents before the host accepts new requests."""
        with self.db.session() as session:
            cancelled, writing = queries.recovery_work(session)
        for job_id in cancelled:
            try:
                self.cancel(job_id)
            except StorageError as exc:
                if exc.code not in RECOVERY_DEFERRED:
                    raise
                logger.warning("Could not reconcile cancelled direct import %s", job_id, exc_info=True)
            except OSError:
                logger.warning("Could not reconcile cancelled direct import %s", job_id, exc_info=True)
        for entry_id, data in writing:
            job_id = data["job_id"]
            if job_id in cancelled:
                continue
            try:
                with self.registry.lease(data["workspace_id"]):
                    root = self.registry.require(data["workspace_id"])
                    expected = self._recoverable_bytes(job_id, entry_id, root, data)
                    if expected is not None:
                        with self._reserve(job_id, entry_id, root, 0, data["size_bytes"]) as reservation:
                            self._publish(job_id, entry_id, root, reservation, expected)
            except StorageError as exc:
                if exc.code not in RECOVERY_DEFERRED:
                    raise
                self._failure(job_id, entry_id, exc.code, exc.diagnostic)
                logger.warning("Could not reconcile direct import frame %s", entry_id, exc_info=True)
            except OSError:
                logger.warning("Could not reconcile direct import frame %s", entry_id, exc_info=True)

    def _settings(self, revision):
        settings = load_storage_settings(self.runtime.root)
        if type(revision) is not int or settings["revision"] != revision:
            raise StorageError("REVISION_CONFLICT",
                               diagnostic=FailureEvidence("validate_import_settings", "revision_mismatch"))

    def preview(self, manifest: PreviewRequest):
        self._settings(manifest.settings_revision)
        files = manifest.files
        typed = None
        catalog_request = None
        if "catalog" in manifest.model_fields_set:
            catalog_request = manifest.catalog.model_dump(mode="json", exclude_unset=True)
            typed = planning.preflight(self.runtime, catalog_request)
            if typed["kind"] != "subframe_collection" and len(files) != 1:
                raise StorageError("INVALID_SOURCES",
                                   diagnostic=FailureEvidence("validate_import_settings", "validate_input"))
        attrs = rules.import_attributes(typed) if typed else manifest.attributes.model_dump(exclude_unset=True)
        planning.require_classified_capture(attrs, typed)
        self.runtime.library.validate_import(attrs)
        if attrs.get("role") == "raw" and attrs.get("file_kind") != "video" and manifest.parallel:
            raise StorageError("INVALID_SOURCES", "A subframe group must use one workspace folder",
                               diagnostic=FailureEvidence("validate_import_settings", "validate_input"))
        targets = plan_import(self.runtime, files, parallel=manifest.parallel, workspace_ids=manifest.workspace_ids)
        workspaces = allocation(files, targets)
        roots = {target["workspace_id"]: self.registry.require(target["workspace_id"]) for target in workspaces}
        group = str(uuid4()) if attrs.get("role") == "raw" and attrs.get("file_kind") != "video" else None
        seen = set()
        entries = []
        for file, target in zip(files, targets, strict=True):
            entry_id = str(uuid4())
            name = disk_name_key(file["name"])
            root = roots[target["workspace_id"]]
            validate_managed_path_length(root, f".staging/direct-{entry_id}.part")
            material_name = typed["fields"]["name"] if typed else (files[0]["name"] if group else file["name"])
            key = managed_relative_key(file["name"], attrs, material_name)
            if name in seen:
                raise StorageError("OBJECT_CONFLICT",
                                   diagnostic=FailureEvidence("validate_import_settings", "duplicate_resource"))
            check_destination(managed_destination(root, key))
            entries.append({**file, **target, "id": entry_id, "relative_key": key})
            seen.add(name)
        preview_id = str(uuid4())
        with self.db.session(transaction="write") as session:
            now = time()
            writes.save_preview(session, preview_id, {
                "entries": entries, "group_id": group, "workspaces": workspaces, "attributes": attrs,
                "settings_revision": manifest.settings_revision, "parallel": manifest.parallel,
                "expires": now + 1800, "catalog": typed, "catalog_request": catalog_request,
                "project": manifest.project.model_dump() if "project" in manifest.model_fields_set else None,
            }, now)
        return {"preview_id": preview_id, "file_count": len(files), "failed": 0,
                "size_bytes": sum(item["size_bytes"] for item in files), "workspaces": workspaces,
                **({"calibration": typed["comparison"]} if typed else {})}

    def start(self, preview_id, key):
        with self.registry.lock(), self.runtime.capacity.lock, self.db.session(transaction="write") as session:
            previous_id = queries.job_for_key(session, key)
            if previous_id is not None and previous_id != preview_id:
                raise StorageError("IDEMPOTENCY_CONFLICT",
                                   diagnostic=FailureEvidence("commit_import", "duplicate_resource"))
            row = queries.plan_or_job(session, preview_id)
            if row is not None and row.kind == queries.JOB:
                if row.data["key"] != key:
                    raise StorageError("IDEMPOTENCY_CONFLICT",
                                       diagnostic=FailureEvidence("commit_import", "duplicate_resource"))
            else:
                row = queries.record(session, preview_id, queries.PREVIEW)
                plan = row.data
                if plan["expires"] < time():
                    raise StorageError("PREVIEW_EXPIRED",
                                       diagnostic=FailureEvidence("commit_import", "state_conflict"))
                self._settings(plan["settings_revision"])
                typed = _recheck_saved_catalog(session, plan)
                for target in plan["workspaces"]:
                    path = self.registry.require(target["workspace_id"])
                    self.runtime.capacity.check(path, target["size_bytes"])
                entries = plan["entries"]
                group = plan["group_id"]
                if group:
                    create_group(session, group, entries[0]["name"], name=typed["fields"]["name"] if typed else None)
                writes.start_job(session, row, key, time_ns())
        return self.status(preview_id)

    def status(self, job_id):
        with self.db.session(transaction="read") as session:
            job = queries.record(session, job_id, queries.JOB).data
            entries = queries.receipt_entries(session, job_id)
        counts = Counter(entry["status"] for entry in entries)
        phase = job["phase"]
        if phase == "importing" and job_id not in self.active_job_ids():
            phase = "paused"
        return {"id": job_id, "group_id": job["group_id"], "phase": phase, "total": job["total"],
                "copied": counts["copied"], "failed": counts["failed"], "pending": counts["pending"],
                "entries": sorted(entries, key=lambda entry: entry["index"]),
                "binding_error": job.get("binding_error"),
                **{key: job[key] for key in ("project_reference", "project_error") if key in job}}

    def _file(self, job_id, entry_id):
        with self.db.session(transaction="read") as session:
            return queries.record(session, job_id, queries.JOB).data, queries.entry(session, job_id, entry_id).data

    def _clear_write(self, job_id, entry_id, root, data, *, remove_destination=False):
        stage = safe_join_workspace(root, f".staging/direct-{entry_id}.part")
        expected = data.get("publish_stat")
        if stage.exists():
            if expected is not None and identity(stage) != expected:
                raise StorageError("RECOVERY_REQUIRED", "Direct import staging identity changed",
                                   diagnostic=FailureEvidence("recover_import", "state_conflict"))
            remove_stage(stage)
        with self.db.session(transaction="write") as session:
            intent = data.get("directory_intent")
            if remove_destination and expected is not None and not queries.location_occupied(session, data):
                dest = safe_join_workspace(root, data["relative_key"])
                if (intent is None or self._matches_directory(dest.parent, intent)) and dest.exists() and identity(dest) == expected:
                    dest.unlink()
            if intent is not None:
                dest = safe_join_workspace(root, data["relative_key"])
                for candidate in (dest.parent, safe_join_workspace(root, intent["stage"])):
                    if self._matches_directory(candidate, intent) and not any(candidate.iterdir()):
                        candidate.rmdir()
                        sync_directory(candidate.parent)
            writes.clear_intent(session, job_id, entry_id)

    def _recoverable_bytes(self, job_id, entry_id, root, data):
        if not data.get("writing"):
            return None
        expected = data.get("publish_stat")
        if expected is not None:
            stage = safe_join_workspace(root, f".staging/direct-{entry_id}.part")
            dest = safe_join_workspace(root, data["relative_key"])
            if stage.exists() or dest.exists() and identity(dest) == expected:
                return expected
        self._clear_write(job_id, entry_id, root, data)
        return None

    def _stage(self, job_id, entry_id, target, lane, root, data, read, cancelled):
        key = data["relative_key"]
        managed_destination(root, key)
        validate_managed_path_length(root, f".staging/direct-{entry_id}.part")
        stage = safe_join_workspace(root, f".staging/direct-{entry_id}.part")
        if stage.exists():
            raise StorageError("OBJECT_CONFLICT",
                               diagnostic=FailureEvidence("stage_import_copy", "state_conflict"))
        with self.db.session(transaction="write") as session:
            active(queries.record(session, job_id, queries.JOB))
            writes.begin_entry_write(session, job_id, entry_id, data, target, lane)
        remaining = data["size_bytes"]
        owns_stage = False
        publish_stat_write_started = False
        try:
            try:
                stream = stage.open("xb")
            except FileExistsError as exc:
                raise StorageError("OBJECT_CONFLICT",
                                   diagnostic=FailureEvidence("stage_import_copy", "state_conflict")) from exc
            with stream:
                owns_stage = True
                while remaining:
                    if cancelled.is_set():
                        raise StorageError("OPERATION_CANCELLED",
                                           diagnostic=FailureEvidence("stage_import_copy", "state_conflict"))
                    if self.runtime.closing.is_set():
                        raise StorageError("STORAGE_BUSY",
                                           diagnostic=FailureEvidence("stage_import_copy", "state_conflict"))
                    block = read(min(1024 * 1024, remaining))
                    if not block or len(block) > remaining:
                        raise StorageError("SOURCE_CHANGED",
                                           diagnostic=FailureEvidence("stage_import_copy", "source_changed"))
                    stream.write(block)
                    remaining -= len(block)
                if read(1):
                    raise StorageError("SOURCE_CHANGED",
                                       diagnostic=FailureEvidence("stage_import_copy", "source_changed"))
                stream.flush()
                os.fsync(stream.fileno())
            expected = identity(stage)
            if expected[0] != data["size_bytes"]:
                raise StorageError("COPY_VERIFY_FAILED",
                                   diagnostic=FailureEvidence("stage_import_copy", "copy_verification_failed"))
            with self.db.session(transaction="write") as session:
                active(queries.record(session, job_id, queries.JOB))
                writes.set_entry_identity(session, job_id, entry_id, expected)
                publish_stat_write_started = True
            return expected
        except BaseException:
            retain = False
            if publish_stat_write_started:
                try:
                    _, current = self._file(job_id, entry_id)
                    retain = current.get("publish_stat") == expected
                except Exception:
                    retain = True
                    logger.exception("Could not verify direct import staged file identity for %s", entry_id)
            removed = not retain
            if owns_stage and not retain:
                try:
                    remove_stage(stage)
                except Exception:
                    logger.exception("Could not remove direct import staging file for %s", entry_id)
                    removed = False
            if removed:
                try:
                    with self.db.session(transaction="write") as session:
                        writes.clear_unstaged_entry(session, job_id, entry_id)
                except Exception:
                    logger.exception("Could not clear direct import staging state for %s", entry_id)
            raise

    @contextmanager
    def _reserve(self, job_id, entry_id, root, needed, managed):
        # Rejecting publication deterministically can discard known bytes. Keep
        # their durable identity for ambiguous failures such as a DB outage.
        try:
            with self.runtime.capacity.reserve(root, needed, managed=managed) as reservation:
                yield reservation
        except StorageError as exc:
            if exc.code in REJECTED_PUBLICATION:
                self._discard_write(job_id, entry_id, root)
            raise

    def _discard_write(self, job_id, entry_id, root):
        try:
            _, data = self._file(job_id, entry_id)
            if data.get("writing"):
                self._clear_write(job_id, entry_id, root, data, remove_destination=True)
        except Exception:
            logger.exception("Could not discard rejected direct import frame %s", entry_id)

    def _matches_directory(self, path, intent):
        return path.is_dir() and self.registry.directory_identity(path) == intent["identity"]

    def _prepare_destination(self, job_id, entry_id, root, dest, data):
        with self.db.session(transaction="read") as session:
            job = queries.record(session, job_id, queries.JOB)
            active(job)
            owned = group_owns_directory(session, data["workspace_id"], job.data["group_id"], data["relative_key"])
        intent = data.get("directory_intent")
        recovered = intent is not None and self._matches_directory(dest.parent, intent)
        check_destination(dest, allow_directory=owned or recovered)
        if dest.parent.is_dir():
            return
        if intent is None:
            key = f".staging/direct-dir-{uuid4().hex}"
            staged = safe_join_workspace(root, key)
            staged.mkdir()
            intent_write_started = False
            try:
                sync_directory(staged.parent)
                intent = {"stage": key, "identity": self.registry.directory_identity(staged)}
                with self.db.session(transaction="write") as session:
                    active(queries.record(session, job_id, queries.JOB))
                    writes.set_directory_intent(session, job_id, entry_id, intent)
                    intent_write_started = True
            except Exception:
                retain = False
                if intent_write_started:
                    try:
                        _, current = self._file(job_id, entry_id)
                        retain = current.get("directory_intent") == intent
                    except Exception:
                        retain = True
                        logger.exception("Could not verify direct import directory intent for %s", entry_id)
                if not retain:
                    try:
                        staged.rmdir()
                    except OSError:
                        logger.exception("Could not remove staged direct import directory for %s", entry_id)
                raise
        else:
            staged = safe_join_workspace(root, intent["stage"])
            if not self._matches_directory(staged, intent):
                raise StorageError("RECOVERY_REQUIRED", "Direct import directory identity changed",
                                   diagnostic=FailureEvidence("publish_import_file", "state_conflict"))
        try:
            dest.parent.parent.mkdir(parents=True, exist_ok=True)
        except FileExistsError as exc:
            raise StorageError("OBJECT_CONFLICT",
                               diagnostic=FailureEvidence("publish_import_file", "state_conflict")) from exc
        check_destination(dest)
        try:
            publish_object(staged, dest.parent)
        except FileExistsError as exc:
            raise StorageError("OBJECT_CONFLICT",
                               diagnostic=FailureEvidence("publish_import_file", "state_conflict")) from exc
        sync_directory(staged.parent)

    def _publish(self, job_id, entry_id, root, reservation, expected):
        _, data = self._file(job_id, entry_id)
        if self.registry.require(data["workspace_id"]) != root:
            raise StorageError("WORKSPACE_IDENTITY_MISMATCH",
                               diagnostic=FailureEvidence("publish_import_file", "state_conflict"))
        stage = safe_join_workspace(root, f".staging/direct-{entry_id}.part")
        dest = safe_join_workspace(root, data["relative_key"])
        with self.runtime.capacity.lock:
            self.runtime.capacity.recheck(reservation, root, 0, data["size_bytes"])
            if stage.exists():
                self._prepare_destination(job_id, entry_id, root, dest, data)
            with self.db.session(transaction="write") as session:
                job = queries.record(session, job_id, queries.JOB)
                active(job)
                row = queries.entry(session, job_id, entry_id)
                if queries.location_occupied(session, data):
                    raise StorageError("OBJECT_CONFLICT",
                                       diagnostic=FailureEvidence("publish_import_file", "duplicate_resource"))
                group_id = job.data["group_id"]
                typed = job.data.get("catalog")
                if typed:
                    group_name = queries.collection_name(session, group_id) if group_id else None
                    if group_name is None:
                        planning.check_frozen_train(session, typed["fields"])
                    if group_name is not None and group_name != typed["fields"]["name"]:
                        raise StorageError("REVISION_CONFLICT",
                                           diagnostic=FailureEvidence("publish_import_file", "revision_mismatch"))
                    catalog_writes.reserve_name(session, typed["fields"]["name"], group_id or entry_id)
                intent = row.data.get("directory_intent")
                if intent is not None and not self._matches_directory(dest.parent, intent):
                    raise StorageError("OBJECT_CONFLICT",
                                       diagnostic=FailureEvidence("publish_import_file", "state_conflict"))
                if stage.exists():
                    owned = group_owns_directory(session, data["workspace_id"], job.data["group_id"], data["relative_key"])
                    check_destination(dest, allow_directory=owned or (
                        intent is not None and self._matches_directory(dest.parent, intent)))
                if not dest.exists():
                    if identity(stage) != expected:
                        raise StorageError("COPY_VERIFY_FAILED",
                                           diagnostic=FailureEvidence("publish_import_file", "copy_verification_failed"))
                    try:
                        publish_object(stage, dest)
                    except FileExistsError as exc:
                        raise StorageError("OBJECT_CONFLICT",
                                           diagnostic=FailureEvidence("publish_import_file", "duplicate_resource")) from exc
                if identity(dest) != expected:
                    raise StorageError("OBJECT_CONFLICT",
                                       diagnostic=FailureEvidence("publish_import_file", "state_conflict"))
                if stage.exists():
                    raise StorageError("RECOVERY_REQUIRED", "Unexpected file at direct import staging path",
                                       diagnostic=FailureEvidence("publish_import_file", "state_conflict"))
                group = queries.record(session, group_id, "import_group") if group_id else None
                size, mtime, *_ = expected
                file = PublishedFile(entry_id, data["name"], size, mtime, data["workspace_id"], data["relative_key"])
                resource = register_file(session, self.runtime.library, file, job.data["attributes"],
                                         catalog=typed, group=group, index=data["index"])
                copied = job.data["copied"] + 1
                completed = copied == job.data["total"]
                binding_error = None
                if completed and typed and job.data["group_id"]:
                    binding_error = catalog_service.finish_bindings(session, resource, typed)
                project_result = None
                if job.data.get("project") and not ({"project_reference", "project_error"} & job.data.keys()):
                    project_result = associate_project(session, job.data["project"], typed, group_id or entry_id)
                writes.record_copy(session, job_id, entry_id, copied, completed, binding_error, project_result)
            self.runtime.capacity.committed(reservation, expected[0])

    def _failure(self, job_id, entry_id, code, evidence):
        with self.db.session(transaction="write") as session:
            writes.fail_entry(session, job_id, entry_id, code, evidence)

    def _try_record_failure(self, job_id, entry_id, code, evidence=None):
        try:
            self._failure(job_id, entry_id, code, evidence)
        except Exception:
            logger.exception("Could not record direct import failure for %s", entry_id)

    def put(self, job_id, entry_id, length, read, preferred=None):
        with self._guard:
            if self.runtime.closing.is_set():
                raise StorageError("STORAGE_BUSY",
                                   diagnostic=FailureEvidence("claim_import_upload", "state_conflict"))
            if entry_id in self._active:
                raise StorageError("STORAGE_BUSY",
                                   diagnostic=FailureEvidence("claim_import_upload", "state_conflict"))
            cancelled = Event()
            self._active[entry_id] = (job_id, cancelled)
        try:
            job, data = self._file(job_id, entry_id)
            retry = data["status"] == "failed"
            try:
                result = self._put(job_id, entry_id, length, read, preferred, cancelled, job, data)
            except StorageError as exc:
                if retry:
                    evidence = exc.diagnostic or FailureEvidence("retry_direct_import_file", "file_copy_failed")
                    runlog.record("operation.attempt", "finished", outcome="failed", stage=evidence.stage,
                                  reason_code=evidence.reason_code, error_code=exc.code, failure_role="propagated",
                                  operation_id=job_id, source="host.storage", attrs={
                                      "operation_kind": "direct_import", "action": "retry", "item_index": data["index"] + 1})
                raise
            if retry:
                runlog.record("operation.attempt", "finished", outcome="succeeded", stage="retry_direct_import_file",
                              operation_id=job_id, source="host.storage",
                              attrs={"operation_kind": "direct_import", "action": "retry", "item_index": data["index"] + 1})
            return result
        finally:
            with self._guard:
                del self._active[entry_id]
                self._guard.notify_all()

    def _put(self, job_id, entry_id, length, read, preferred, cancelled, job, data):
        copied = data["status"] == "copied"
        if not copied and (job["phase"] != "importing" or job.get("cancel_requested")):
            raise StorageError("OPERATION_CANCELLED",
                               diagnostic=FailureEvidence("claim_import_upload", "state_conflict"))
        if length != data["size_bytes"]:
            self._try_record_failure(job_id, entry_id, "SOURCE_CHANGED",
                                     FailureEvidence("receive_import_file", "source_changed"))
            raise StorageError("SOURCE_CHANGED",
                               diagnostic=FailureEvidence("receive_import_file", "source_changed"))
        if copied:
            return {"id": entry_id, "status": "copied", "workspace_id": data["workspace_id"]}
        target = data["workspace_id"]
        if preferred and preferred != target:
            if not job["parallel"] or preferred not in job["lanes"]:
                raise StorageError("INVALID_REQUEST",
                                   diagnostic=FailureEvidence("receive_import_file", "validate_input"))
            if not data.get("writing"):
                target = preferred
        lane = job["lanes"][target]
        try:
            with ExitStack() as locks:
                def checkpoint():
                    if cancelled.is_set():
                        raise StorageError("OPERATION_CANCELLED",
                                           diagnostic=FailureEvidence("receive_import_file", "state_conflict"))
                    if self.runtime.closing.is_set():
                        raise StorageError("STORAGE_BUSY",
                                           diagnostic=FailureEvidence("receive_import_file", "state_conflict"))
                root = self.registry.require(target)
                locks.enter_context(self.writers.claim(root, checkpoint=checkpoint))
                locks.enter_context(self.registry.lease(target, checkpoint=checkpoint))
                _, latest = self._file(job_id, entry_id)
                if latest != data:
                    raise StorageError("STORAGE_BUSY",
                                       diagnostic=FailureEvidence("receive_import_file", "state_conflict"))
                if self.registry.require(target) != root:
                    raise StorageError("WORKSPACE_IDENTITY_MISMATCH",
                                       diagnostic=FailureEvidence("receive_import_file", "state_conflict"))
                expected = self._recoverable_bytes(job_id, entry_id, root, data)
                if expected is None and data.get("writing"):
                    _, data = self._file(job_id, entry_id)
                needed = 0 if expected else data["size_bytes"]
                with self._reserve(job_id, entry_id, root, needed, data["size_bytes"]) as reservation:
                    if expected is None:
                        expected = self._stage(job_id, entry_id, target, lane, root, data, read, cancelled)
                        self.runtime.capacity.materialized(reservation, expected[0])
                    self._publish(job_id, entry_id, root, reservation, expected)
        except StorageError as exc:
            if exc.code == "WORKSPACE_NOT_FOUND":
                self._try_record_failure(job_id, entry_id, "DIRECT_IMPORT_REPLAN_REQUIRED",
                                         FailureEvidence("receive_import_file", "lookup_missing"))
                raise StorageError("DIRECT_IMPORT_REPLAN_REQUIRED",
                                   diagnostic=FailureEvidence("receive_import_file", "lookup_missing")) from exc
            if exc.code not in ("STORAGE_BUSY", "OPERATION_CANCELLED"):
                self._try_record_failure(job_id, entry_id, exc.code, exc.diagnostic)
            raise
        except FileExistsError as exc:
            logger.exception("Unexpected file-exists error during direct import %s", entry_id)
            raise StorageError("INTERNAL_STORAGE_ERROR") from exc
        except OSError as exc:
            code = "INSUFFICIENT_DISK_SPACE" if exc.errno == errno.ENOSPC or getattr(exc, "winerror", 0) == 112 else "FILE_COPY_FAILED"
            reason = "insufficient_disk_space" if code == "INSUFFICIENT_DISK_SPACE" else "file_copy_failed"
            evidence = FailureEvidence("receive_import_file", reason)
            self._try_record_failure(job_id, entry_id, code, evidence)
            raise StorageError(code, diagnostic=evidence) from exc
        return {"id": entry_id, "status": "copied", "workspace_id": target}

    def cancel(self, job_id):
        with self.db.session(transaction="write") as session:
            writes.request_cancel(session, job_id)
        with self._guard:
            for active_id, cancelled in self._active.values():
                if active_id == job_id:
                    cancelled.set()
        with self.db.session() as session:
            unfinished = queries.unfinished_writes(session, job_id)
        for entry_id, data in unfinished:
            target = data["workspace_id"]
            try:
                with self.registry.lease(target, timeout=3):
                    root = self.registry.require(target)
                    _, latest = self._file(job_id, entry_id)
                    if latest.get("writing") and latest["status"] != "copied":
                        self._clear_write(job_id, entry_id, root, latest, remove_destination=True)
            except StorageError as exc:
                if exc.code == "WORKSPACE_NOT_FOUND":
                    # The location is gone, so nothing there can still be written.
                    self._clear_intent(job_id, entry_id)
                elif exc.code in RECOVERY_DEFERRED:
                    logger.warning("Cannot reclaim direct import frame %s: %s", entry_id, exc.code)
                else:
                    raise
            except OSError:
                logger.warning("Cannot reclaim direct import frame %s", entry_id, exc_info=True)
        with self.db.session(transaction="write") as session:
            writes.finish_cancel(session, job_id)
        result = self.status(job_id)
        runlog.record("operation.attempt", "finished", outcome="succeeded", stage="request_direct_import_cancel",
                      operation_id=job_id, source="host.storage",
                      attrs={"operation_kind": "direct_import", "action": "cancel",
                             "operation_phase": result["phase"]})
        return result

    def _clear_intent(self, job_id, entry_id):
        with self.db.session(transaction="write") as session:
            writes.clear_intent(session, job_id, entry_id, unfinished_only=True)
