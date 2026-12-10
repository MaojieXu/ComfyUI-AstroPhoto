"""Validate and remove owned files before committing catalog changes."""

import errno
import logging
from contextlib import ExitStack, contextmanager

from sqlalchemy.exc import SQLAlchemyError

from ...core.config import read_json, sync_directory, write_json_atomically
from ...core.errors import FailureEvidence, StorageError
from ...database.catalog_models import SubframeCollection
from ...storage.manager import fingerprint, source_stat
from ...storage.paths import checked_path, safe_join_workspace
from ...system import runlog
from ...storage.workspace_state import FILE_UNAVAILABLE, UNAVAILABLE_OR_MISSING, coded
from ..catalog import queries as catalog_queries
from ..catalog import rules as catalog_rules
from ..catalog import writes as catalog_writes
from . import managed_queries, managed_writes
from . import queries as library_queries
from . import writes as library_writes
from .deletion_impact import check_deletion_approval, inspect_deletion

logger = logging.getLogger(__name__)


def named_target(session, selector):
    from .resolution import resolve_in_session

    found = resolve_in_session(session, selector.name, file_name=selector.file_name, file_path=selector.file_path)
    kind, ident = found["kind"], found["resource"]["id"]
    member_id = found.get("member", {}).get("id")
    if selector.expected_id is not None and selector.expected_id != ident:
        raise StorageError("REVISION_CONFLICT",
                           diagnostic=FailureEvidence("resolve_deletion_target", "revision_mismatch"))
    if selector.expected_member_id is not None and selector.expected_member_id != member_id:
        raise StorageError("REVISION_CONFLICT",
                           diagnostic=FailureEvidence("resolve_deletion_target", "revision_mismatch"))
    return kind, ident, member_id


def deletion_impact(runtime, kind, ident, member_id=None, *, selector=None):
    with runtime.db.session(transaction="read") as session:
        if selector is not None:
            kind, ident, member_id = named_target(session, selector)
        target = managed_queries.deletion_target(session, kind, ident, member_id)
        return inspect_deletion(session, *target, files=ManagedDeletion(runtime, None))


def deletion_receipt(ident, impact, files):
    return {"id": ident, "deleted": True, "removed_asset_ids": impact["asset_ids"], **files.receipt(),
            "cleanup_pending": files.cleanup_pending,
            "removed_associations": {key: len(impact[key]) for key in ("projects", "calibration_bindings", "sources")}}


def remove_collection(runtime, ident, body, *, selector=None):
    failure = None
    with deletion_session(runtime, collection_id=ident) as (session, files):
        if selector is not None and named_target(session, selector) != ("subframe_collection", ident, None):
            raise StorageError("REVISION_CONFLICT",
                               diagnostic=FailureEvidence("resolve_deletion_target", "revision_mismatch"))
        row = catalog_queries.require(session, SubframeCollection, ident)
        if "revision" in body:
            catalog_rules.revision(row, body["revision"], "resolve_deletion_target")
        catalog_queries.read_dates(session, row.id)
        impact = check_deletion_approval(session, "subframe_collection", row.id, None, body, files)
        candidates = files.prepare(session, impact)
        completed = []
        for key, candidate in candidates:
            try:
                files.remove(key, candidate)
            except StorageError as exc:
                failure = exc
                break
            completed.append(key)
        if failure is None:
            managed_writes.remove_collection(session, row, completed)
        elif completed:
            library_writes.remove_assets(session, completed)
            catalog_writes.touch_collection(session, row)
    if failure is not None:
        evidence = failure.diagnostic or FailureEvidence("delete_managed_file", "write_failed")
        runlog.record("asset.change", "finished", outcome="partial" if completed else "failed",
                      error_code=failure.code, stage=evidence.stage, reason_code=evidence.reason_code,
                      failure_role="primary", source="host.storage", attrs={
                          "action": "delete_collection", "entity_type": "subframe_collection", "entity_id": ident,
                          "total_count": len(impact["asset_ids"]), "deleted_count": len(completed),
                          "remaining_count": len(impact["asset_ids"]) - len(completed),
                          "failed_asset_id": key, "cleanup_pending": files.cleanup_pending,
                      })
        raise StorageError(failure.code, str(failure), details={
            **(failure.details or {}), "removed_asset_ids": completed,
            "remaining_asset_ids": impact["asset_ids"][len(completed):],
            "cleanup_pending": files.cleanup_pending,
        }, diagnostic=failure.diagnostic or FailureEvidence("delete_managed_file", "write_failed"))
    receipt = deletion_receipt(row.id, impact, files)
    runlog.record("asset.change", "finished", outcome="succeeded", stage="delete_collection",
                  source="host.storage", attrs={
                      "action": "delete_collection", "entity_type": "subframe_collection", "entity_id": ident,
                      "total_count": len(receipt["removed_asset_ids"]), "deleted_count": len(receipt["removed_asset_ids"]),
                      "remaining_count": 0, "cleanup_pending": receipt["cleanup_pending"],
                  })
    return receipt


def remove_file(runtime, kind, ident, member_id, body, *, selector=None):
    with deletion_session(runtime) as (session, files):
        if selector is not None and named_target(session, selector) != (kind, ident, member_id):
            raise StorageError("REVISION_CONFLICT",
                               diagnostic=FailureEvidence("resolve_deletion_target", "revision_mismatch"))
        kind, target, member = managed_queries.deletion_target(session, kind, ident, member_id)
        if kind == "subframe_collection" and member is None:
            raise StorageError("INVALID_REQUEST")
        impact = check_deletion_approval(session, kind, target, member, body, files)
        if "revision" in body and (type(body["revision"]) is not int or body["revision"] != impact["revision"]):
            raise StorageError("REVISION_CONFLICT",
                               diagnostic=FailureEvidence("resolve_deletion_target", "revision_mismatch"))
        if member:
            catalog_queries.read_dates(session, target)
        deleted_id = member or target
        log_type = ("subframe" if member else catalog_queries.image_result_type(session, target)
                    if kind == "image_result" else kind)
        for key, candidate in files.prepare(session, impact):
            files.remove(key, candidate)
        if member:
            record = catalog_queries.require(session, SubframeCollection, target)
            catalog_writes.touch_collection(session, record)
        library_queries.asset(session, deleted_id)
        library_writes.remove_assets(session, [deleted_id])
    receipt = deletion_receipt(deleted_id, impact, files)
    runlog.record("asset.change", "finished", outcome="succeeded", stage="delete_managed_file",
                  source="host.storage", attrs={
                      "action": "delete", "entity_type": log_type, "entity_id": deleted_id,
                      "total_count": 1, "deleted_count": 1, "remaining_count": 0,
                      "cleanup_pending": receipt["cleanup_pending"],
                  })
    return receipt


@contextmanager
def deletion_session(runtime, *, collection_id=None):
    with ExitStack() as leases:
        files = ManagedDeletion(runtime, leases)
        try:
            with runtime.db.session(transaction="write") as session:
                yield session, files
        except StorageError as exc:
            if not files.removed:
                raise
            if collection_id is not None:
                _record_unconfirmed_collection(collection_id, files, exc.code)
            raise StorageError(exc.code, str(exc), details={
                **(exc.details or {}), "deleted_files": list(files.removed), "catalog_state": "unconfirmed",
            }, diagnostic=exc.diagnostic or FailureEvidence("commit_deletion", "write_failed")) from exc
        except SQLAlchemyError as exc:
            if not files.removed:
                raise
            if collection_id is not None:
                _record_unconfirmed_collection(collection_id, files, "RECOVERY_REQUIRED")
            logger.exception("Catalog transaction failed after removing managed files")
            raise StorageError("RECOVERY_REQUIRED", "Files were deleted before catalog changes could be confirmed", details={
                "deleted_files": list(files.removed), "catalog_state": "unconfirmed",
            }, diagnostic=FailureEvidence("commit_deletion", "write_failed")) from exc
        except Exception as exc:
            if not files.removed:
                raise
            if collection_id is not None:
                _record_unconfirmed_collection(collection_id, files, "INTERNAL_STORAGE_ERROR")
            logger.exception("Catalog deletion failed after removing managed files")
            raise StorageError("INTERNAL_STORAGE_ERROR", details={
                "deleted_files": list(files.removed), "catalog_state": "unconfirmed",
            }, diagnostic=FailureEvidence("commit_deletion", "write_failed")) from exc
        files.finish()


def _record_unconfirmed_collection(collection_id, files, code):
    runlog.record("asset.change", "finished", outcome="unconfirmed", stage="commit_deletion",
                  error_code=code, reason_code="write_failed", failure_role="primary",
                  source="host.storage", attrs={
                      "action": "delete_collection", "entity_type": "subframe_collection", "entity_id": collection_id,
                      "removed_file_count": len(files.removed),
                  })


class ManagedDeletion:
    def __init__(self, runtime, leases):
        self.runtime = runtime
        self.leases = leases
        self.completed = []
        self.removed = []
        self.cleanup_pending = False

    def _prepare(self, session, record_id, location, *, root=None):
        asset = library_queries.asset(session, record_id)
        parts = location.relative_key.split("/")
        imported = (len(parts) == 4 and parts[0] == "objects" and parts[3] == asset.name
                    and parts[1] in {"subframes", "videos", "masters", "images"})
        formal = library_queries.formal_output(session, record_id) if parts[0] == "outputs" else None
        if not imported and not (formal and formal.workspace_id == location.workspace_id
                                 and formal.relative_key == location.relative_key and parts[-1] == asset.name):
            raise StorageError("MANAGED_FILE_OWNERSHIP_UNKNOWN",
                               diagnostic=FailureEvidence("verify_managed_file", "state_conflict"))
        if root is None:
            root = self.runtime.workspaces.require(location.workspace_id)
        path = safe_join_workspace(root, location.relative_key)
        marker = checked_path(self.runtime.root / "runtime" / f"catalog-delete-{record_id}.json")
        expected = dict(location=location.id, workspace=location.workspace_id, key=location.relative_key,
                        size=asset.size_bytes, mtime=asset.mtime_ns)
        previous = read_json(marker) if marker.exists() else None
        if previous is not None and previous.get("target") != expected:
            raise StorageError("RECOVERY_REQUIRED", "The interrupted deletion target has changed",
                               diagnostic=FailureEvidence("verify_managed_file", "state_conflict"))
        try:
            info = source_stat(path)
        except StorageError as exc:
            if exc.code != "SOURCE_NOT_FOUND" or previous is None:
                raise
            return record_id, path, marker, previous, imported, False
        if info.st_nlink != 1:
            raise StorageError("MANAGED_FILE_SHARED",
                               diagnostic=FailureEvidence("verify_managed_file", "state_conflict"))
        if (info.st_size, info.st_mtime_ns) != (asset.size_bytes, asset.mtime_ns):
            raise StorageError("SOURCE_CHANGED", diagnostic=FailureEvidence("verify_managed_file", "source_changed"))
        identity = fingerprint(info)
        if previous is not None and previous.get("identity") != identity:
            raise StorageError("SOURCE_CHANGED", diagnostic=FailureEvidence("verify_managed_file", "source_changed"))
        return record_id, path, marker, dict(target=expected, identity=identity), imported, True

    def prepare(self, session, impact):
        locations = managed_queries.file_locations(session, impact["asset_ids"])
        for workspace in sorted({location.workspace_id for _, location in locations if location.workspace_id}):
            self.leases.enter_context(self.runtime.workspaces.lease(workspace))
        expected = {file["asset_id"]: file for file in impact["files"]}
        candidates = []
        for key, location in locations:
            candidate = self._prepare(session, key, location)
            state = expected[key]
            if state.get("identity") != candidate[3]["identity"] or state.get("present") != candidate[5]:
                raise StorageError("SOURCE_CHANGED", diagnostic=FailureEvidence("verify_managed_file", "source_changed"))
            candidates.append((key, candidate))
        return candidates

    def inspect(self, session, record_ids):
        result = []
        for key, location in managed_queries.file_locations(session, record_ids):
            file = dict(asset_id=key, workspace_id=location.workspace_id, relative_key=location.relative_key)
            try:
                candidate = self._prepare(session, key, location)
                file.update(identity=candidate[3]["identity"], present=candidate[5])
            except StorageError as exc:
                if not coded(exc, UNAVAILABLE_OR_MISSING | FILE_UNAVAILABLE | {
                        "MANAGED_FILE_OWNERSHIP_UNKNOWN", "MANAGED_FILE_SHARED", "SOURCE_CHANGED", "RECOVERY_REQUIRED"}):
                    raise
                file["blocked"] = exc.code
            result.append(file)
        return result

    def remove(self, key, candidate):
        record_id, path, marker, intent, imported, present = candidate
        try:
            if present:
                if not marker.exists():
                    write_json_atomically(marker, intent, replace=False)
                info = source_stat(path)
                if info.st_nlink != 1:
                    raise StorageError("MANAGED_FILE_SHARED",
                                       diagnostic=FailureEvidence("delete_managed_file", "state_conflict"))
                if fingerprint(info) != intent["identity"]:
                    raise StorageError("SOURCE_CHANGED",
                                       diagnostic=FailureEvidence("delete_managed_file", "source_changed"))
                path.unlink()
            self.removed.append(record_id)
            sync_directory(path.parent)
        except (OSError, StorageError) as exc:
            code = exc.code if isinstance(exc, StorageError) else "MANAGED_FILE_DELETE_FAILED"
            raise StorageError(code, "Could not finish deleting the managed file", details={
                **self.receipt(), "failed_asset_id": record_id, "file_name": path.name,
            }, diagnostic=FailureEvidence("delete_managed_file", "write_failed")) from exc
        self.completed.append((marker, path.parent if imported else None))

    def receipt(self):
        return {"deleted_files": list(self.removed)}

    def finish(self):
        for marker, directory in self.completed:
            if directory is not None:
                try:
                    directory.rmdir()
                except OSError as exc:
                    if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST, errno.ENOENT):
                        self.cleanup_pending = True
                        logger.warning("Could not remove a completed catalog directory", exc_info=True)
                        continue
            try:
                marker.unlink(missing_ok=True)
            except OSError:
                self.cleanup_pending = True
                logger.warning("Could not clean up a completed catalog deletion", exc_info=True)
