"""Workspace identity, registration and write coordination."""

import os
import shutil
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from filelock import FileLock, Timeout
from sqlalchemy import literal_column, or_, select
from sqlalchemy.orm import aliased

from ..core.config import read_json, write_json_atomically
from ..core.errors import FailureEvidence, StorageError
from .config import load_storage_settings, write_storage_settings
from ..database.library_models import FormalOutput, LibraryRecord
from ..database.models import Asset, AssetLocation, StorageLocation, StorageOperation
from .initializer import DEFAULT_CACHE, WORKSPACE_MARKER, acquire_bootstrap_lock, claim_directory, marker_matches
from .paths import canonicalize_root, checked_path, safe_join_workspace, validate_no_overlap, volume_identity

TERMINAL = ("completed", "failed", "cancelled")
WORKSPACE_DIRS = ("objects", ".staging")
WORKSPACE_FAILURES = {
    "offline": ("WORKSPACE_OFFLINE", "workspace_offline"),
    "read_only": ("WORKSPACE_READ_ONLY", "workspace_read_only"),
    "disabled": ("WORKSPACE_DISABLED", "workspace_disabled"),
    "identity_mismatch": ("WORKSPACE_IDENTITY_MISMATCH", "workspace_identity_mismatch"),
    "partial": ("WORKSPACE_FILES_MISSING", "workspace_files_missing"),
    "error": ("WORKSPACE_ERROR", "workspace_access_failed"),
}


def _is_volume_root(path: Path) -> bool:
    return path.is_absolute() and path == path.parent


def check_idle_workspace_writes(session, workspace_ids=None):
    """Keep locations fixed until pending direct writes and result intake can recover."""
    job = aliased(LibraryRecord)
    entry = aliased(LibraryRecord)
    pending = select(entry.id).join(job, job.id == entry.data["job_id"].as_string()).where(
        job.kind == "direct_import", job.data["phase"].as_string() == "importing",
        entry.kind == "direct_import_entry", entry.data["writing"].as_boolean().is_(True),
    )
    intake = select(LibraryRecord.id).where(LibraryRecord.kind == "node_result_intake")
    if workspace_ids is not None:
        pending = pending.where(entry.data["workspace_id"].as_string().in_(workspace_ids))
        intake = intake.where(LibraryRecord.data["workspace_id"].as_string().in_(workspace_ids))
    if session.scalar(pending.limit(1)) or session.scalar(intake.limit(1)):
        raise StorageError("STORAGE_BUSY")


def formal_receipt_key(output):
    filename = {"siril-autostretch-v1": "stretched.fit", "siril-single-fits-v1": "result.fit"}.get(
        output.provenance.get("producer"))
    if filename and output.relative_key == f"outputs/{output.id}/{filename}":
        return f"outputs/{output.id}/manifest.json"
    return None


class WorkspaceRegistry:
    def __init__(self, root, instance_id, database):
        self.root = root
        self.instance_id = instance_id
        self.db = database
        self.host_temp = None
        self._known_evidence = {}

    def identity(self, workspace_id):
        return {"format_version": 1, "instance_id": self.instance_id, "workspace_id": workspace_id}

    def _evidence_path(self, workspace_id):
        return checked_path(self.root / "runtime" / f"workspace-{workspace_id}.json")

    def forget_evidence(self, workspace_id):
        """Discard local identity evidence for an unregistered location."""
        self._evidence_path(workspace_id).unlink(missing_ok=True)
        self._known_evidence.pop(workspace_id, None)

    def _evidence(self, workspace_id):
        path = self._evidence_path(workspace_id)
        try:
            info = path.stat()
        except FileNotFoundError:
            return {}
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise StorageError("RECOVERY_REQUIRED", "Unsafe workspace location record",
                               diagnostic=FailureEvidence("read_workspace_evidence", "store_path_unsafe"))
        try:
            evidence = read_json(path)
        except FileNotFoundError as exc:
            raise StorageError("RECOVERY_REQUIRED", "Workspace location record disappeared while reading",
                               diagnostic=FailureEvidence("read_workspace_evidence", "read_failed")) from exc
        except ValueError as exc:
            raise StorageError("RECOVERY_REQUIRED", "Invalid workspace location record",
                               diagnostic=FailureEvidence("read_workspace_evidence", "read_failed")) from exc
        if (not isinstance(evidence.get("path"), str) or not evidence["path"]
                or not isinstance(evidence.get("volume"), str) or not evidence["volume"]
                or type(evidence.get("inode")) is not int or evidence["inode"] < 0
                or type(evidence.get("partial")) is not bool):
            raise StorageError("RECOVERY_REQUIRED", "Invalid workspace location record",
                               diagnostic=FailureEvidence("read_workspace_evidence", "read_failed"))
        return evidence

    @staticmethod
    def directory_identity(path):
        return {"volume": volume_identity(path), "inode": path.stat().st_ino}

    def record_evidence(self, workspace_id, path, *, partial=False, replace=True):
        evidence = {
            **self.directory_identity(path), "path": str(path), "partial": partial,
        }
        write_json_atomically(self._evidence_path(workspace_id), evidence, replace=replace)
        self._known_evidence[workspace_id] = evidence

    def capture_existing_identities(self, *, creating=False):
        for location in self.list():
            path = Path(location.root_path)
            try:
                matches = marker_matches(path, WORKSPACE_MARKER, self.identity(location.id))
            except OSError:
                continue
            if not matches:
                continue
            try:
                evidence = self._evidence(location.id)
            except OSError:
                continue
            if creating and not evidence:
                self.record_evidence(location.id, path, replace=False)
            elif evidence:
                current = {**self.directory_identity(path), "path": str(path)}
                if all(evidence[key] == value for key, value in current.items()):
                    self._known_evidence[location.id] = evidence

    def verify_location(self, workspace_id, path):
        current = {**self.directory_identity(path), "path": str(path)}
        details = {"workspace_id": workspace_id, "path": str(path)}
        evidence = self._evidence(workspace_id)
        if evidence and any(evidence[k] != v for k, v in current.items()):
            raise StorageError("WORKSPACE_IDENTITY_MISMATCH", "Workspace location record conflicts with its directory",
                               details=details,
                               diagnostic=FailureEvidence("verify_workspace_binding", "state_conflict"))
        previous = self._known_evidence.get(workspace_id)
        if previous and any(previous.get(k) != v for k, v in current.items()):
            raise StorageError("WORKSPACE_IDENTITY_MISMATCH", "Workspace directory identity changed", details=details,
                               diagnostic=FailureEvidence("verify_workspace_binding", "state_conflict"))

    def verify_restored_bindings(self):
        """Check snapshot paths against the current root's independent location records."""
        for location in self.list():
            if self._evidence(location.id).get("path") != location.root_path:
                raise StorageError(
                    "RECOVERY_REQUIRED", "Database backup does not match the current workspace locations",
                    details={"workspace_id": location.id, "path": location.root_path},
                )

    def require_default_workspace(self, workspace_id):
        location = self.get(workspace_id)
        status = self.check_status(location, inspect_contents=False)["status"]
        if status not in {"online", "read_only"}:
            code, reason = WORKSPACE_FAILURES[status]
            raise StorageError(
                code, "Default Workspace location cannot be verified",
                details={"path": location.root_path, "workspace_id": workspace_id},
                diagnostic=FailureEvidence("verify_default_workspace", reason),
            )
        self.verify_location(workspace_id, Path(location.root_path))

    def audit_files(self, workspace_id, root):
        with self.db.session() as session:
            entries = list(session.execute(
                select(AssetLocation.asset_id, AssetLocation.relative_key, Asset.size_bytes, Asset.mtime_ns)
                .join(Asset, Asset.id == AssetLocation.asset_id)
                .where(AssetLocation.workspace_id == workspace_id)
                .order_by(AssetLocation.relative_key)
            ))
            registered = {entry.relative_key for entry in entries}
            for output in session.scalars(select(FormalOutput).where(FormalOutput.workspace_id == workspace_id)):
                if output.relative_key not in registered:
                    entries.append((output.id, output.relative_key, output.provenance.get("size_bytes"),
                                    output.provenance.get("mtime_ns")))
                if (key := formal_receipt_key(output)) is not None:
                    entries.append((output.id, key, None, None))
        missing = []
        corroborated = False
        for asset_id, key, size, mtime in entries:
            try:
                path = safe_join_workspace(root, key)
                info = path.stat()
                if not path.is_file() or (size is not None and info.st_size != size):
                    raise ValueError("File does not match its registration")
                corroborated |= info.st_mtime_ns == mtime
            except (OSError, StorageError, ValueError):
                missing.append({"asset_id": asset_id, "relative_key": key})
        return missing, corroborated

    def lock(self):
        return acquire_bootstrap_lock(self.root)

    @contextmanager
    def lease(self, workspace_id, *, timeout=0, checkpoint=None):
        try:
            lock = FileLock(checked_path(self.root / "runtime/locks" / f"workspace-{workspace_id}.lock"), timeout=timeout)
            if checkpoint is None:
                with lock:
                    yield
            else:
                while True:
                    checkpoint()
                    try:
                        lock.acquire(timeout=0.2)
                        break
                    except Timeout:
                        continue
                try:
                    checkpoint()
                    yield
                finally:
                    lock.release()
        except Timeout as exc:
            raise StorageError("STORAGE_BUSY") from exc

    def get(self, workspace_id):
        with self.db.session() as session:
            location = session.get(StorageLocation, workspace_id)
            if location is None:
                raise StorageError("WORKSPACE_NOT_FOUND",
                                   diagnostic=FailureEvidence("read_workspace", "lookup_missing"))
            return location

    def list(self):
        with self.db.session() as session:
            # Existing SQLite rowids preserve the order in which workspaces were registered.
            return list(session.scalars(select(StorageLocation).order_by(literal_column("storage_locations.rowid"))))

    def ordered(self):
        rows = self.list()
        settings = load_storage_settings(self.root)
        order = settings.get("workspace_order", [settings["workspace"]["default_workspace_id"]])
        by_id = {row.id: row for row in rows}
        return [by_id[key] for key in order if key in by_id] + [row for row in rows if row.id not in order]

    def reserved(self, exclude=None):
        with self.db.session() as session:
            paths = [Path(r.root_path) for r in session.scalars(select(StorageLocation)) if r.id != exclude]
        return paths

    def candidate(self, path, *, exclude=None, cache=False):
        target = canonicalize_root(path)
        settings = load_storage_settings(self.root)
        reserved = self.reserved(exclude)
        if not cache:
            reserved.append(Path(settings["cache"]["path"]))
            if self.host_temp is not None:
                reserved.append(self.host_temp)
        allowed = None
        if cache:
            allowed = self.root / DEFAULT_CACHE
        elif exclude:
            recorded = next((row for row in self.list() if row.id == exclude), None)
            if recorded is not None and target == canonicalize_root(recorded.root_path):
                # Re-checking a registered location must not conflict with the Data Root
                # that already owns it.
                allowed = target
        validate_no_overlap(target, reserved, self.root, allowed)
        if not target.parent.is_dir():
            raise StorageError("STORAGE_PATH_UNWRITABLE", "Target parent must exist")
        return target

    def _create(self, path, name, workspace_id):
        claim_directory(path, WORKSPACE_MARKER, self.identity(workspace_id))
        for part in WORKSPACE_DIRS:
            checked_path(path / part).mkdir(exist_ok=True)
        with self.db.session() as session:
            session.add(StorageLocation(id=workspace_id, name=name, root_path=str(path),
                                        canonical_root=os.path.normcase(str(path))))
        return self.get(workspace_id)

    def ensure_default(self, manifest, settings):
        initial_id = manifest["initial_workspace_id"]
        default_id = settings["workspace"]["default_workspace_id"]
        if not manifest["initialized"]:
            if default_id != initial_id:
                raise StorageError("RECOVERY_REQUIRED")
            existing = self.list()
            if not existing:
                self._create(self.root / "storage", "Local", initial_id)
            elif (len(existing) != 1 or existing[0].id != initial_id
                  or Path(existing[0].root_path) != self.root / "storage"):
                raise StorageError("RECOVERY_REQUIRED")
            if self.check_status(self.get(initial_id))["status"] != "online":
                raise StorageError("RECOVERY_REQUIRED", "Default Workspace identity or permissions are invalid")
        self.get(default_id)

    def register(self, path, name):
        name = validate_name(name)
        with self.lock():
            workspace_id = str(uuid4())
            selected = Path(path)
            volume_root = _is_volume_root(selected)
            target = self.candidate(selected / f"AstroPhoto-{workspace_id}" if volume_root else selected)
            if volume_root:
                target.mkdir(exist_ok=False)
            if target.is_dir() and any(target.iterdir()) and not (target / WORKSPACE_MARKER).exists():
                raise StorageError("TARGET_NOT_EMPTY",
                                   diagnostic=FailureEvidence("register_workspace", "state_conflict"))
            marker = checked_path(target / WORKSPACE_MARKER)
            if marker.exists():
                # Reconcile an interrupted registration only while the directory has no business data.
                try:
                    identity = read_json(marker)
                    from uuid import UUID
                    prior = str(UUID(identity["workspace_id"]))
                    empty_layout = all(
                        child.name == WORKSPACE_MARKER or (
                            child.name in WORKSPACE_DIRS and checked_path(child).is_dir() and not any(child.iterdir())
                        ) for child in target.iterdir()
                    )
                except (ValueError, TypeError, AttributeError, KeyError, OSError) as exc:
                    raise StorageError("WORKSPACE_IDENTITY_MISMATCH",
                                       diagnostic=FailureEvidence("register_workspace", "read_failed")) from exc
                if not empty_layout or identity != self.identity(prior) or any(row.id == prior for row in self.list()):
                    raise StorageError("WORKSPACE_IDENTITY_MISMATCH",
                                       diagnostic=FailureEvidence("register_workspace", "state_conflict"))
                workspace_id = prior
            location = self._create(target, name, workspace_id)
            self.record_evidence(workspace_id, target)
            return self.check_status(location)

    def check_status(self, location, *, inspect_contents=True, include_missing=False):
        path = Path(location.root_path)
        status = "offline"
        total = free = None
        missing = []
        try:
            checked_path(path)
            if path.is_dir():
                evidence = self._evidence(location.id)
                known_path = evidence.get("path") == str(path)
                wrong_directory = known_path and any(
                    evidence.get(key) != value for key, value in self.directory_identity(path).items())
                if wrong_directory or not marker_matches(path, WORKSPACE_MARKER, self.identity(location.id)):
                    status = "identity_mismatch"
                else:
                    usage = shutil.disk_usage(path)
                    total, free = usage.total, usage.free
                    status = "online" if os.access(path, os.W_OK | os.X_OK) and path.stat().st_mode & 0o222 else "read_only"
                    if inspect_contents:
                        missing, _ = self.audit_files(location.id, path)
                        if missing and status == "online":
                            status = "partial"
        except StorageError as exc:
            if exc.code != "INVALID_STORAGE_PATH":
                raise
            status = "error"
        except OSError:
            status = "error"
        underlying_status = status
        if not location.enabled:
            status = "disabled"
        result = {"id": location.id, "name": location.name, "root_path": str(path), "enabled": location.enabled,
                "revision": location.revision, "status": status, "underlying_status": underlying_status,
                "missing_count": len(missing), "total_bytes": total, "free_bytes": free}
        if include_missing:
            result["missing"] = missing[:100]
        return result

    def validate(self, workspace_id):
        with self.lease(workspace_id):
            location = self.get(workspace_id)
            view = self.check_status(location, include_missing=True)
            if view["status"] in {"online", "partial"}:
                try:
                    with tempfile.TemporaryFile(dir=checked_path(Path(location.root_path) / ".staging")):
                        pass
                except PermissionError:
                    view["status"] = "read_only"
                except (OSError, StorageError):
                    view["status"] = "error"
            return view

    def require(self, workspace_id, *, write=True):
        location = self.get(workspace_id)
        status = self.check_status(location, inspect_contents=False)["status"]
        if status != "online" and (write or status != "read_only"):
            code, reason = WORKSPACE_FAILURES[status]
            raise StorageError(code, diagnostic=FailureEvidence("use_workspace", reason))
        return Path(location.root_path)

    def update(self, workspace_id, revision, *, name=None, enabled=None, default=False):
        self.get(workspace_id)
        with self.lease(workspace_id), self.lock():
            settings = load_storage_settings(self.root)
            is_default = settings["workspace"]["default_workspace_id"] == workspace_id
            if enabled is False and (default or is_default):
                raise StorageError("DEFAULT_WORKSPACE_REQUIRED",
                                   diagnostic=FailureEvidence("update_workspace", "state_conflict"))
            location = self.get(workspace_id)
            expected = settings["revision"] if default else location.revision
            if type(revision) is not int or expected != revision:
                raise StorageError("REVISION_CONFLICT",
                                   diagnostic=FailureEvidence("update_workspace", "revision_mismatch"))
            if default:
                if name is not None or enabled is not None:
                    raise StorageError("INVALID_REQUEST", "Set default separately",
                                       diagnostic=FailureEvidence("update_workspace", "validate_input"))
                self.require(workspace_id)
                settings["workspace"]["default_workspace_id"] = workspace_id
                write_storage_settings(self.root, settings, settings["revision"])
            else:
                with self.db.session() as session:
                    row = session.get(StorageLocation, workspace_id)
                    if name is not None:
                        row.name = validate_name(name)
                    if enabled is not None:
                        row.enabled = enabled
                    row.revision += 1
            return self.check_status(self.get(workspace_id))

    def check_removal(self, session, workspace_id, revision):
        row = session.get(StorageLocation, workspace_id)
        if row is None:
            raise StorageError("WORKSPACE_NOT_FOUND",
                               diagnostic=FailureEvidence("remove_workspace", "lookup_missing"))
        if type(revision) is not int or row.revision != revision:
            raise StorageError("REVISION_CONFLICT",
                               diagnostic=FailureEvidence("remove_workspace", "revision_mismatch"))
        if not session.scalar(select(StorageLocation.id).where(StorageLocation.id != workspace_id).limit(1)):
            raise StorageError("DEFAULT_WORKSPACE_REQUIRED",
                               diagnostic=FailureEvidence("remove_workspace", "state_conflict"))
        check_idle_workspace_writes(session, {workspace_id})
        active = session.scalars(select(StorageOperation).where(StorageOperation.kind == "import", or_(
            StorageOperation.phase.not_in(TERMINAL), StorageOperation.receipt["cleanup_pending"].as_boolean().is_(True))))
        if any(op.plan.get("workspace_id") == workspace_id for op in active):
            raise StorageError("STORAGE_BUSY",
                               diagnostic=FailureEvidence("remove_workspace", "state_conflict"))
        return row


def validate_name(name):
    if not isinstance(name, str) or not name.strip() or len(name) > 120:
        raise StorageError("INVALID_WORKSPACE_NAME")
    return name.strip()

