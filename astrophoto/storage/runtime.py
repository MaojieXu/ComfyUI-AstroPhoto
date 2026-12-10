"""Storage service composition and live state."""

from __future__ import annotations

import os
import logging
import atexit
from contextlib import ExitStack
from pathlib import Path
from threading import Event, Lock
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

from filelock import Timeout
from sqlalchemy import or_, select

from ..core.config import validate_canvas_preview, validate_preview_input_factor, write_json_atomically
from ..core.errors import FailureEvidence, StorageError
from ..database.manager import DatabaseManager
from ..database.models import StorageOperation
from .cache import CacheManager
from .capacity import VolumeCapacity
from .config import load_storage_settings, validate_limit, write_storage_settings
from .initializer import (
    CACHE_MARKER, DATABASE_FILE, DEFAULT_CACHE, DEFAULT_CACHE_LIMIT_GIB, TRANSFER_MARKER, WORKSPACE_MARKER,
    acquire_bootstrap_lock, check_data_root,
    ensure_data_root, load_manifest, load_or_create_manifest, load_or_create_settings,
    marker_matches, require_initialized_database,
)
from .locations import TERMINAL, WORKSPACE_DIRS, WorkspaceRegistry, check_idle_workspace_writes
from .paths import canonicalize_root, checked_path
from .node_results import NodeResultStore
from .notices import record_notice
from .operations import Operations
from .recovery import bootstrap_database, pending_deletion_cleanup

logger = logging.getLogger(__name__)


def busy_error(exc: Timeout) -> StorageError:
    """Translate a lock timeout, keeping any runtime that still owns the lock."""
    error = StorageError("STORAGE_BUSY")
    if hasattr(exc, "_astrophoto_unclosed_runtime"):
        error._astrophoto_unclosed_runtime = exc._astrophoto_unclosed_runtime
    return error


def _event_id(manifest, event):
    return str(uuid5(NAMESPACE_URL, f"astrophoto:{manifest['instance_id']}:{event}"))


def _restore_settings(root, manifest, database_path):
    path = checked_path(root / "config/settings.json")
    database = DatabaseManager(database_path, read_only=True)
    try:
        database.health(instance_id=manifest["instance_id"])
        registry = WorkspaceRegistry(root, manifest["instance_id"], database)
        workspace = registry.get(manifest["initial_workspace_id"])
        workspace_path = checked_path(Path(workspace.root_path))
        if (not workspace.enabled or not marker_matches(workspace_path, WORKSPACE_MARKER,
                                                       registry.identity(workspace.id))):
            raise StorageError("RECOVERY_REQUIRED", "Default workspace identity cannot be verified")
        registry.verify_location(workspace.id, workspace_path)
        settings = {"schema_version": 1, "revision": 0,
                    "workspace": {"default_workspace_id": workspace.id, "write_policy": "default"},
                    "cache": {"path": str(root / DEFAULT_CACHE), "max_size_gb": DEFAULT_CACHE_LIMIT_GIB},
                    "settings_restore_event_id": str(uuid4())}
        # Commit the event ID with the replacement so startup can record it after an interruption.
        write_json_atomically(path, settings, replace=False)
        return settings
    finally:
        database.engine.dispose()


class StorageRuntime:
    """Data root, workspace, cache, capacity and job state for one host.

    Business services are composed by ``astrophoto.app.AstroPhotoRuntime``;
    this class owns storage resources only.
    """

    def __init__(self, root, manifest, database, environ):
        self.root = root
        self.instance_lock = None
        self.root_lock = None
        self.coordination_lock = None
        self.closing = Event()
        self._close_lock = Lock()
        self._closed = False
        self._close_started = False
        self.business_stops = []
        self._close_startup_failure = False
        self._stopped = set()
        self._cleanup_registered = False
        self.formal_processing = Lock()
        self.db = database
        self.workspaces = WorkspaceRegistry(root, manifest["instance_id"], database)
        self.initial_workspace_id = manifest["initial_workspace_id"]
        self.lock_directory_id = (root / "runtime/locks").stat()
        self.capacity = VolumeCapacity(self.workspaces)
        self.cache = CacheManager(self.workspaces)
        self.node_results = NodeResultStore(root, budget=self.cache.node_budget)
        self.environ = dict(environ)
        self.operations = Operations(self)

    @classmethod
    def initialize(cls, root, environ, *, recover_cache=False, host_temp=None, validate_default=False, progress=None):
        if progress:
            progress("checking_directory")
        root = canonicalize_root(root)
        check_data_root(root)
        if checked_path(root / TRANSFER_MARKER).exists():
            raise StorageError("RECOVERY_REQUIRED", "This Data Root is a previous snapshot")
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            return cls._initialize(root, environ, recover_cache, host_temp, validate_default, progress)
        except Timeout as exc:
            raise busy_error(exc) from exc

    @classmethod
    def _initialize(cls, root, environ, recover_cache, host_temp, validate_default, progress):
        service = None
        database = None
        try:
            with acquire_bootstrap_lock(root):
                if progress:
                    progress("preparing_config")
                manifest = load_or_create_manifest(root)
                creating = not manifest["initialized"]
                if creating:
                    ensure_data_root(root)
                settings = None
                if creating or checked_path(root / "config/settings.json").exists():
                    settings = load_or_create_settings(root, manifest)
                if progress:
                    progress("preparing_database")
                database_path = root / DATABASE_FILE if creating else require_initialized_database(root)
                if settings is None:
                    settings = _restore_settings(root, manifest, database_path)
                if event_id := settings.get("settings_restore_event_id"):
                    defaults = ["workspace", "cache", "preview", "volume_quotas", "location_quotas", "workspace_order"]
                    record_notice(root, "settings_restored", {"path": str(root), "defaults": defaults},
                                  event_id=event_id, pending=True)
                database = DatabaseManager(database_path)
                if creating:
                    bootstrap_database(root, database, manifest)
                else:
                    database.initialize(manifest["instance_id"], creating=False)
                if progress:
                    progress("preparing_storage")
                service = cls(root, manifest, database, environ)
                service.workspaces.ensure_default(manifest, settings)
                service.workspaces.capture_existing_identities(creating=creating)
                if validate_default:
                    service.workspaces.require_default_workspace(settings["workspace"]["default_workspace_id"])
                if host_temp is not None:
                    service.cache.use_host_temp(host_temp)
                service.cache.initialize_node_cache(creating=creating)
                if progress:
                    progress("finalizing")
                if creating:
                    record_notice(root, "storage_created", {"path": str(root)},
                                  event_id=_event_id(manifest, "created"), pending=True)
                    completed_manifest = {key: value for key, value in manifest.items() if key != "bootstrap_database"}
                    write_json_atomically(root / "config/manifest.json", {**completed_manifest, "initialized": True})
            if recover_cache and not creating:
                service.cache.clear_after_session()
            service.node_results.recover()
            return service
        except BaseException as exc:
            try:
                if service is not None:
                    service.close(startup_failure=True)
                elif database is not None:
                    database.engine.dispose()
            except BaseException:
                logger.exception("Could not clean up partially initialized storage")
                if service is not None:
                    service.retain_for_cleanup()
                    exc._astrophoto_unclosed_runtime = service
            raise

    def retain_for_cleanup(self):
        """Keep a failed startup's resources alive and retry cleanup at process exit."""
        if not self._cleanup_registered:
            atexit.register(self._cleanup_at_exit)
            self._cleanup_registered = True

    def _cleanup_at_exit(self):
        self._cleanup_registered = False
        self.close()

    def _layout_settings(self):
        manifest = load_manifest(self.root)
        if (not manifest["initialized"] or manifest["instance_id"] != self.workspaces.instance_id
                or manifest["initial_workspace_id"] != self.initial_workspace_id
                or checked_path(self.root / TRANSFER_MARKER).exists()):
            raise StorageError("RECOVERY_REQUIRED", "Storage manifest does not identify the active instance",
                               diagnostic=FailureEvidence("apply_storage_layout", "state_conflict"))
        return load_storage_settings(self.root)

    def _layout_workspaces(self, settings):
        if self.closing.is_set():
            raise StorageError("STORAGE_BUSY",
                               diagnostic=FailureEvidence("apply_storage_layout", "storage_closing"))
        if self.db.path != self.root / DATABASE_FILE:
            raise StorageError("RECOVERY_REQUIRED", "Active database path changed",
                               diagnostic=FailureEvidence("apply_storage_layout", "state_conflict"))
        try:
            self.db.health(instance_id=self.workspaces.instance_id)
        except StorageError as exc:
            raise StorageError(exc.code, str(exc), details={"path": str(self.db.path)},
                               diagnostic=exc.diagnostic) from exc
        ids = sorted(row.id for row in self.workspaces.list() if row.enabled)
        for workspace_id in ids:
            try:
                if str(UUID(workspace_id)) != workspace_id:
                    raise ValueError()
            except (ValueError, TypeError, AttributeError) as exc:
                raise StorageError("RECOVERY_REQUIRED", "Invalid registered workspace ID",
                                   diagnostic=FailureEvidence("apply_storage_layout", "read_failed")) from exc
        if settings["workspace"]["default_workspace_id"] not in ids:
            raise StorageError("RECOVERY_REQUIRED", "The default workspace has no enabled registration",
                               diagnostic=FailureEvidence("apply_storage_layout", "state_conflict"))
        return ids

    def _layout_gaps(self, settings, workspace_ids):
        if not checked_path(self.root / "storage").is_dir():
            raise StorageError("RECOVERY_REQUIRED", "The managed storage directory is missing",
                               details={"path": str(self.root / "storage")},
                               diagnostic=FailureEvidence("apply_storage_layout", "read_failed"))
        cache = self.workspaces.candidate(settings["cache"]["path"], cache=True)
        optional_cache = cache == self.root / DEFAULT_CACHE and not cache.exists()
        if not optional_cache and not marker_matches(cache, CACHE_MARKER, self.cache.identity):
            raise StorageError("CACHE_IDENTITY_MISMATCH", details={"path": str(cache)},
                               diagnostic=FailureEvidence("apply_storage_layout", "state_conflict"))
        directories = {}
        for workspace_id in workspace_ids:
            location = self.workspaces.get(workspace_id)
            path = Path(location.root_path)
            details = {"workspace_id": workspace_id, "path": str(path)}
            try:
                workspace = checked_path(path)
                if not workspace.is_dir():
                    raise StorageError("WORKSPACE_OFFLINE",
                                       diagnostic=FailureEvidence("apply_storage_layout", "state_conflict"))
                self.workspaces.verify_location(workspace_id, workspace)
                self.workspaces.require(workspace_id)
                self.workspaces.candidate(workspace, exclude=workspace_id)
                missing, _ = self.workspaces.audit_files(workspace_id, workspace)
                if missing:
                    raise StorageError("WORKSPACE_FILES_MISSING", "Registered workspace files are missing",
                                       diagnostic=FailureEvidence("apply_storage_layout", "read_failed"))
                for part in WORKSPACE_DIRS:
                    directory = checked_path(workspace / part)
                    if not directory.exists():
                        directories[f"storage/{workspace_id}/{part}/"] = directory
                    elif not directory.is_dir():
                        raise StorageError("RECOVERY_REQUIRED", f"Expected directory at {directory}",
                                           diagnostic=FailureEvidence("apply_storage_layout", "store_path_unsafe"))
            except StorageError as exc:
                raise StorageError(exc.code, str(exc), details=details, diagnostic=exc.diagnostic) from exc
        if directories:
            with self.db.session() as session:
                pending = session.scalars(select(StorageOperation).where(StorageOperation.kind == "import", or_(
                    StorageOperation.phase.not_in(TERMINAL),
                    StorageOperation.receipt["cleanup_pending"].as_boolean().is_(True),
                )))
                affected = {key.split("/")[1] for key in directories}
                check_idle_workspace_writes(session, affected)
                for operation in pending:
                    if operation.plan.get("workspace_id") in affected:
                        raise StorageError("STORAGE_BUSY",
                                           diagnostic=FailureEvidence("apply_storage_layout", "state_conflict"))
        return directories

    def _checked_lock_directory(self):
        lock_dir = checked_path(self.root / "runtime/locks")
        if not lock_dir.is_dir() or not os.path.samestat(lock_dir.stat(), self.lock_directory_id):
            raise StorageError("RECOVERY_REQUIRED", "The live storage lock directory is missing or was replaced",
                               details={"path": str(lock_dir)},
                               diagnostic=FailureEvidence("apply_storage_layout", "store_path_unsafe"))
        return lock_dir

    def ensure_layout(self):
        """Reconcile the live instance without re-running host startup or resetting identities."""
        lock_dir = self._checked_lock_directory()
        settings = self._layout_settings()
        workspace_ids = self._layout_workspaces(settings)
        with ExitStack() as locks:
            for workspace_id in workspace_ids:
                lock_file = checked_path(lock_dir / f"workspace-{workspace_id}.lock")
                if lock_file.exists() and (not lock_file.is_file() or lock_file.stat().st_nlink != 1):
                    raise StorageError("RECOVERY_REQUIRED", "Unsafe workspace lock",
                                       diagnostic=FailureEvidence("apply_storage_layout", "store_path_unsafe"))
                locks.enter_context(self.workspaces.lease(workspace_id))
            locks.enter_context(self.workspaces.lock())
            self._checked_lock_directory()
            current = self._layout_settings()
            if current != settings or self._layout_workspaces(current) != workspace_ids:
                raise StorageError("STORAGE_BUSY",
                                   diagnostic=FailureEvidence("apply_storage_layout", "state_conflict"))
            directories = self._layout_gaps(current, workspace_ids)
            for path in directories.values():
                checked_path(path).mkdir()
            if directories and self._layout_gaps(current, workspace_ids):
                raise StorageError("RECOVERY_REQUIRED", "Storage layout changed during initialization",
                                   diagnostic=FailureEvidence("apply_storage_layout", "state_conflict"))
            return {"status": "ready", "data_root": str(self.root), "created": list(directories),
                    "checks": dict.fromkeys(("config", "database", "storage", "runtime"), "ready")}

    def update_settings(self, revision, workspace=None, cache=None, *, preview_canvas=None, preview_default_factor=None):
        with self.workspaces.lock():
            settings = load_storage_settings(self.root)
            if type(revision) is not int or settings["revision"] != revision:
                raise StorageError("REVISION_CONFLICT",
                                   diagnostic=FailureEvidence("apply_storage_settings", "revision_mismatch"))
            if workspace is not None:
                self.workspaces.require(workspace)
                settings["workspace"]["default_workspace_id"] = workspace
            if cache is not None:
                settings["cache"]["max_size_gb"] = validate_limit(cache)
            if preview_canvas is not None:
                settings.setdefault("preview", {})["canvas"] = validate_canvas_preview(preview_canvas)
            if preview_default_factor is not None:
                settings.setdefault("preview", {})["default_factor"] = validate_preview_input_factor(preview_default_factor)
            write_storage_settings(self.root, settings, revision)
            settings.pop("settings_restore_event_id", None)
            return settings

    def snapshot(self, source):
        database = self.db.health()
        settings = load_storage_settings(self.root)
        default_id = settings["workspace"]["default_workspace_id"]
        workspaces = [self.workspaces.check_status(row, include_missing=True) for row in self.workspaces.ordered()]
        for row in workspaces:
            row["is_default"] = row["id"] == default_id
            with self.capacity.lock:
                row.update(self.capacity._location_balance(row["id"]))
        cache = self.cache.status(settings)
        healthy = cache["status"] == "online" and any(
            row["is_default"] and row["status"] in {"online", "partial"} for row in workspaces
        )
        return {"status": "ready" if healthy else "degraded", "data_root": {"path": str(self.root), "source": source},
                "database": database, "settings_revision": settings["revision"],
                "default_workspace_id": default_id, "workspaces": workspaces,
                "pending_deletion_cleanup": pending_deletion_cleanup(self),
                "volumes": self.capacity.snapshot(workspaces), "cache": cache}

    @property
    def cache_path(self):
        return self.cache.active_path(load_storage_settings(self.root))

    def close(self, *, startup_failure=False, retain_coordination=False):
        with self._close_lock:
            if self._closed:
                return
            if not self._close_started:
                self._close_started = True
                self._close_startup_failure = startup_failure
            self.closing.set()
            first_error = None
            stops = [*self.business_stops,
                     ("storage operations", lambda: self.operations.close(startup_failure=self._close_startup_failure))]
            for name, stop in stops:
                if name in self._stopped:
                    continue
                try:
                    stop()
                    self._stopped.add(name)
                except Exception as exc:
                    if first_error is None:
                        first_error = exc
                    else:
                        logger.exception("Additional failure stopping %s", name)
            if first_error is not None:
                # A failed stop cannot prove that the associated files are idle.
                raise first_error
            with self.formal_processing:
                self.node_results.close()
                self.cache.clear_after_session()
            self.db.engine.dispose()
            if self.root_lock is not None:
                self.root_lock.release()
            if self.instance_lock is not None:
                self.instance_lock.release()
            if self.coordination_lock is not None and not retain_coordination:
                self.coordination_lock.release()
                self.coordination_lock = None
            self._closed = True
            if self._cleanup_registered:
                atexit.unregister(self._cleanup_at_exit)
                self._cleanup_registered = False

