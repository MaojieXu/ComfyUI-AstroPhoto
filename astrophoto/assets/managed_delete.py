"""Validate and remove owned files before committing catalog changes."""

import logging
import os
import errno
import stat
from contextlib import ExitStack, contextmanager
from pathlib import Path
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from ..core.config import read_json, sync_directory, write_json_atomically
from ..core.errors import StorageError
from ..database.library_models import FormalOutput
from ..database.models import Asset, AssetLocation
from ..database.catalog_models import CalibrationMaster, ImageResult, ProjectNode, Subframe, SubframeCollection
from ..storage.manager import fingerprint, source_stat
from ..storage.paths import checked_path, safe_join_workspace
from . import catalog
from .deletion_impact import check_deletion_approval
from .service import external_file, external_registrations

logger = logging.getLogger(__name__)


def pending_cleanup_count(runtime):
    """Count remaining internal deletion markers whose asset is no longer registered."""
    candidates = set()
    with os.scandir(checked_path(runtime.root / "runtime")) as entries:
        for entry in entries:
            if not entry.name.startswith("catalog-delete-") or not entry.name.endswith(".json"):
                continue
            ident = entry.name[len("catalog-delete-"):-len(".json")]
            try:
                if str(UUID(ident)) != ident:
                    continue
                info = Path(entry.path).lstat()
            except (ValueError, FileNotFoundError):
                continue
            if stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not getattr(info, "st_file_attributes", 0) & 0x400:
                candidates.add(ident)
    existing = set()
    ordered = sorted(candidates)
    with runtime.db.session(transaction="read") as session:
        for start in range(0, len(ordered), 500):
            existing.update(session.scalars(select(Asset.id).where(Asset.id.in_(ordered[start:start + 500]))))
    return len(candidates - existing)


def deletion_target(session, kind, ident, member_id=None):
    if kind == "asset_lookup":
        if frame := session.get(Subframe, ident):
            return "subframe_collection", frame.collection_id, ident
        for candidate in ("calibration_master", "image_result", "video"):
            if session.get(catalog.MODELS[candidate], ident):
                return candidate, ident, None
        return "asset", ident, None
    return catalog.choice(kind, {"subframe_collection", "image_result", "video", "calibration_master"}), ident, member_id


def deletion_receipt(ident, impact, files):
    return {"id": ident, "deleted": True, "removed_asset_ids": impact["asset_ids"], **files.receipt(),
            "cleanup_pending": files.cleanup_pending,
            "removed_associations": {key: len(impact[key]) for key in ("projects", "calibration_bindings", "sources")}}


def remove_collection(runtime, ident, body):
    failure = None
    with deletion_session(runtime) as (session, files):
        row = catalog.require(session, SubframeCollection, ident)
        if "revision" in body:
            catalog.revision(row, body["revision"])
        catalog.read_dates(session, row.id)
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
            session.execute(delete(ProjectNode).where(ProjectNode.kind == "subframe_collection", ProjectNode.resource_id == row.id))
            for model in (CalibrationMaster, ImageResult):
                for item in session.scalars(select(model).where(model.source_collection_id == row.id)):
                    item.source_collection_id = None
            runtime.library._remove_assets(session, completed, removed_collection_id=row.id)
            catalog.forget_dates(session, [row.id])
            session.delete(row)
        elif completed:
            runtime.library._remove_assets(session, completed)
            row.revision += 1
            row.updated_at_utc = catalog.now()
            catalog.touch_dates(session, row.id)
    if failure is not None:
        raise StorageError(failure.code, str(failure), details={
            **(failure.details or {}), "removed_asset_ids": completed,
            "remaining_asset_ids": impact["asset_ids"][len(completed):],
            "cleanup_pending": files.cleanup_pending,
        })
    return deletion_receipt(row.id, impact, files)


def remove_file(runtime, kind, ident, member_id, body):
    with deletion_session(runtime) as (session, files):
        kind, target, member = deletion_target(session, kind, ident, member_id)
        if kind == "subframe_collection" and member is None:
            raise StorageError("INVALID_REQUEST")
        impact = check_deletion_approval(session, kind, target, member, body, files)
        if "revision" in body and (type(body["revision"]) is not int or body["revision"] != impact["revision"]):
            raise StorageError("REVISION_CONFLICT")
        if member:
            catalog.read_dates(session, target)
        deleted_id = member or target
        for key, candidate in files.prepare(session, impact):
            files.remove(key, candidate)
        if member:
            record = session.get(SubframeCollection, target)
            record.revision += 1
            record.updated_at_utc = catalog.now()
            catalog.touch_dates(session, record.id)
        runtime.library._remove_asset(session, deleted_id)
    return deletion_receipt(deleted_id, impact, files)


@contextmanager
def deletion_session(runtime):
    with ExitStack() as leases:
        files = ManagedDeletion(runtime, leases)
        try:
            with runtime.db.session(transaction="write") as session:
                yield session, files
        except StorageError as exc:
            if not files.removed:
                raise
            raise StorageError(exc.code, str(exc), details={
                **(exc.details or {}), "deleted_files": list(files.removed), "catalog_state": "unconfirmed",
            }) from exc
        except SQLAlchemyError as exc:
            if not files.removed:
                raise
            logger.exception("Catalog transaction failed after removing managed files")
            raise StorageError("RECOVERY_REQUIRED", "Files were deleted before catalog changes could be confirmed", details={
                "deleted_files": list(files.removed), "catalog_state": "unconfirmed",
            }) from exc
        except Exception as exc:
            if not files.removed:
                raise
            logger.exception("Catalog deletion failed after removing managed files")
            raise StorageError("INTERNAL_STORAGE_ERROR", details={
                "deleted_files": list(files.removed), "catalog_state": "unconfirmed",
            }) from exc
        files.finish()


class ManagedDeletion:
    def __init__(self, runtime, leases):
        self.runtime = runtime
        self.leases = leases
        self.completed = []
        self.removed = []
        self.preserved = []
        self.cleanup_pending = False

    def _prepare(self, session, record_id, location):
        asset = self.runtime.library._asset(session, record_id)
        parts = location.relative_key.split("/")
        imported = (len(parts) == 4 and parts[0] == "objects" and parts[3] == asset.name
                    and parts[1] in {"subframes", "videos", "masters", "images"})
        formal = session.get(FormalOutput, record_id) if parts[0] == "outputs" else None
        if not imported and not (formal and formal.workspace_id == location.workspace_id
                                 and formal.relative_key == location.relative_key and parts[-1] == asset.name):
            raise StorageError("MANAGED_FILE_OWNERSHIP_UNKNOWN")
        root = self.runtime.workspaces.require(location.workspace_id)
        path = safe_join_workspace(root, location.relative_key)
        if any(row.asset_id != record_id for row in external_registrations(session, path)):
            raise StorageError("MANAGED_FILE_SHARED")
        marker = checked_path(self.runtime.root / "runtime" / f"catalog-delete-{record_id}.json")
        expected = dict(location=location.id, workspace=location.workspace_id, key=location.relative_key,
                        size=asset.size_bytes, mtime=asset.mtime_ns)
        previous = read_json(marker) if marker.exists() else None
        if previous is not None and previous.get("target") != expected:
            raise StorageError("RECOVERY_REQUIRED", "The interrupted deletion target has changed")
        try:
            info = source_stat(path)
        except StorageError as exc:
            if exc.code != "SOURCE_NOT_FOUND" or previous is None:
                raise
            return record_id, path, marker, previous, imported, False
        if info.st_nlink != 1:
            raise StorageError("MANAGED_FILE_SHARED")
        if (info.st_size, info.st_mtime_ns) != (asset.size_bytes, asset.mtime_ns):
            raise StorageError("SOURCE_CHANGED")
        identity = fingerprint(info)
        if previous is not None and previous.get("identity") != identity:
            raise StorageError("SOURCE_CHANGED")
        return record_id, path, marker, dict(target=expected, identity=identity), imported, True

    def prepare(self, session, impact):
        locations = self.locations(session, impact["asset_ids"])
        for workspace in sorted({location.workspace_id for _, location in locations if location.workspace_id}):
            self.leases.enter_context(self.runtime.workspaces.lease(workspace))
        expected = {file["asset_id"]: file for file in impact["files"]}
        candidates = []
        for key, location in locations:
            candidate = None
            if location.storage_mode == "managed":
                candidate = self._prepare(session, key, location)
                state = expected[key]
                if state.get("identity") != candidate[3]["identity"] or state.get("present") != candidate[5]:
                    raise StorageError("SOURCE_CHANGED")
            candidates.append((key, candidate))
        return candidates

    def inspect(self, session, record_ids):
        result = []
        for key, location in self.locations(session, record_ids):
            file = dict(asset_id=key, storage_mode=location.storage_mode, workspace_id=location.workspace_id,
                        relative_key=location.relative_key, external_key=location.external_key)
            if location.external_collection_id is not None:
                file["external_key"] = os.path.normcase(str(external_file(session, location)))
            if location.storage_mode == "managed":
                try:
                    candidate = self._prepare(session, key, location)
                    file.update(identity=candidate[3]["identity"], present=candidate[5])
                except StorageError as exc:
                    if exc.code not in {"MANAGED_FILE_OWNERSHIP_UNKNOWN", "MANAGED_FILE_SHARED", "SOURCE_CHANGED",
                                        "SOURCE_NOT_FOUND", "SOURCE_UNREADABLE", "INVALID_STORAGE_PATH",
                                        "INVALID_RELATIVE_KEY", "RECOVERY_REQUIRED", "STORAGE_BUSY", "WORKSPACE_NOT_FOUND",
                                        "WORKSPACE_OFFLINE", "WORKSPACE_DISABLED", "WORKSPACE_IDENTITY_MISMATCH",
                                        "WORKSPACE_PARTIAL", "WORKSPACE_ERROR", "WORKSPACE_READ_ONLY"}:
                        raise
                    file["blocked"] = exc.code
            result.append(file)
        return result

    @staticmethod
    def locations(session, record_ids):
        found = {}
        for start in range(0, len(record_ids), 500):
            rows = session.scalars(select(AssetLocation).where(AssetLocation.asset_id.in_(record_ids[start:start + 500])))
            for row in rows:
                if row.asset_id in found:
                    raise StorageError("LIBRARY_RECORD_REFERENCED", "The asset has multiple file registrations")
                found[row.asset_id] = row
        if len(found) != len(record_ids):
            raise StorageError("ASSET_NOT_FOUND")
        return [(key, found[key]) for key in record_ids]

    def remove(self, key, candidate):
        if candidate is None:
            self.preserved.append(key)
            return
        record_id, path, marker, intent, imported, present = candidate
        try:
            if present:
                if not marker.exists():
                    write_json_atomically(marker, intent, replace=False)
                info = source_stat(path)
                if info.st_nlink != 1:
                    raise StorageError("MANAGED_FILE_SHARED")
                if fingerprint(info) != intent["identity"]:
                    raise StorageError("SOURCE_CHANGED")
                path.unlink()
            self.removed.append(record_id)
            sync_directory(path.parent)
        except (OSError, StorageError) as exc:
            code = exc.code if isinstance(exc, StorageError) else "MANAGED_FILE_DELETE_FAILED"
            raise StorageError(code, "Could not finish deleting the managed file", details={
                **self.receipt(), "failed_asset_id": record_id, "file_name": path.name,
            }) from exc
        self.completed.append((marker, path.parent if imported else None))

    def receipt(self):
        return {"deleted_files": list(self.removed), "preserved_external_files": list(self.preserved)}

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
