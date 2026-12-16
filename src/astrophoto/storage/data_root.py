"""Coordinate host startup from the fixed user Data Root."""

import logging
import sys
from contextlib import contextmanager
from uuid import UUID

from filelock import FileLock, Timeout

from ..core.config import read_json, write_json_atomically
from ..core.errors import StorageError
from .config import load_storage_settings
from .initializer import (
    check_data_root, ensure_top_level_directories, is_initial_logs, load_manifest, new_manifest,
    storage_directory_exists,
)
from .paths import canonicalize_root, checked_path

logger = logging.getLogger(__name__)


class DataRoots:
    def __init__(self, root):
        self.anchor = canonicalize_root(root)
        storage_directory_exists(self.anchor / "config")
        self.catalog = self.anchor / "config/roots.json"
        self.lock_path = self.anchor / "config/root-catalog.lock"

    @staticmethod
    def _read_record(path):
        try:
            path = checked_path(path)
            if path.stat().st_nlink != 1 or not path.is_file():
                raise ValueError("Expected a regular file with a single link")
            return read_json(path)
        except FileNotFoundError:
            return None
        except (OSError, ValueError, StorageError) as exc:
            raise StorageError("RECOVERY_REQUIRED", "Data Root coordination record cannot be read",
                               details={"path": str(path)}) from exc

    def _read(self):
        catalog = self._read_record(self.catalog)
        if catalog is None:
            return None
        try:
            ((instance, entry),) = catalog.items()
            if str(UUID(instance)) != instance or type(entry["opened"]) is not bool:
                raise ValueError("Invalid Data Root registration")
            seed = entry.get("initial_manifest")
            if seed is not None and (entry["opened"] or seed["instance_id"] != instance
                                     or str(UUID(seed["initial_workspace_id"])) != seed["initial_workspace_id"]
                                     or seed["initialized"] is not False or seed["format_version"] != 1):
                raise ValueError("Invalid initial Data Root registration")
        except (AttributeError, TypeError, ValueError, KeyError) as exc:
            raise StorageError("RECOVERY_REQUIRED", "Invalid Data Root coordination record",
                               details={"path": str(self.catalog)}) from exc
        return catalog

    def _catalog_lock(self):
        return FileLock(self._lock_file(self.lock_path), timeout=5)

    @staticmethod
    def _lock_file(path):
        path = checked_path(path)
        if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
            raise StorageError("INVALID_STORAGE_PATH", "Unsafe Data Root lock", details={"path": str(path)})
        return path

    def _require_catalog(self):
        catalog = self._read()
        if catalog is None:
            raise StorageError("RECOVERY_REQUIRED", "Data Root coordination record is missing",
                               details={"path": str(self.catalog)})
        return catalog

    def _active_identity(self, instance, entry, path):
        identity = self._require_manifest(path)
        seed = entry.get("initial_manifest")
        if (identity["instance_id"] != instance
                or (seed is not None and identity["initial_workspace_id"] != seed["initial_workspace_id"])):
            raise StorageError("RECOVERY_REQUIRED", "Data Root does not match its active instance",
                               details={"path": str(path / "config/manifest.json")})
        if seed is None and not identity["initialized"]:
            raise StorageError("RECOVERY_REQUIRED", "Registered Data Root has an incomplete manifest",
                               details={"path": str(path / "config/manifest.json")})
        return identity

    def active_root(self):
        """Resolve the registered root without creating files or waiting for open."""
        catalog = self._read()
        if catalog is None:
            return self.anchor
        ((instance, entry),) = catalog.items()
        path = self.anchor
        if entry.get("initial_manifest") is None:
            self._active_identity(instance, entry, path)
        return path

    @contextmanager
    def lock_active_root(self):
        """Protect writes to a registered root while its runtime is offline."""
        self._require_catalog()
        lease = None
        try:
            with self._catalog_lock():
                ((instance, entry),) = self._require_catalog().items()
                path = self.anchor
                self._active_identity(instance, entry, path)
                lease = self._instance_lock(instance)
            yield path
        finally:
            if lease is not None:
                original_error = sys.exc_info()[1]
                try:
                    lease.release()
                except Exception:
                    if original_error is None:
                        raise
                    logger.exception("Could not release the active Data Root instance lock")

    @staticmethod
    def _require_manifest(path):
        config = path / "config"
        storage_directory_exists(config)
        manifest = config / "manifest.json"
        try:
            manifest.lstat()
        except FileNotFoundError:
            missing = [str(manifest)]
            settings = config / "settings.json"
            try:
                settings.lstat()
            except FileNotFoundError:
                missing.append(str(settings))
            raise StorageError("RECOVERY_REQUIRED", f"Active Data Root is unavailable: {path}",
                               details={"missing_config": missing}) from None
        return load_manifest(path)

    def _check_initial_contents(self, *, provisioning=False):
        check_data_root(self.anchor)
        for name in ("config", "database", "storage", "runtime", "storage-recovery"):
            directory = self.anchor / name
            if not storage_directory_exists(directory):
                continue
            allowed = {self.lock_path} if name == "config" else set()
            if name == "config" and provisioning:
                allowed.add(self.catalog)
            if name == "runtime" and is_initial_logs(directory / "logs"):
                allowed.add(directory / "logs")
            if any(child not in allowed for child in directory.iterdir()):
                self._require_manifest(self.anchor)
                raise StorageError("RECOVERY_REQUIRED", "Existing Data Root has no usable coordination record",
                                   details={"path": str(self.catalog)})

    def _provision(self):
        self._check_initial_contents()
        manifest = new_manifest()
        instance = manifest["instance_id"]
        catalog = {instance: {"opened": False, "initial_manifest": manifest}}
        write_json_atomically(self.catalog, catalog, replace=False)
        return catalog

    def _instance_lock(self, instance):
        return self._write_lock(self.anchor / "config" / f"{instance}.lock")

    @staticmethod
    def _write_lock(path):
        path = DataRoots._lock_file(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = FileLock(path, timeout=0, thread_local=False)
        try:
            lock.acquire()
        except Timeout as exc:
            raise StorageError("STORAGE_BUSY", "This AstroPhoto instance is already open") from exc
        return lock

    def open(self, factory):
        path = self.anchor
        if self._read() is None:
            self._check_initial_contents()
            checked_path(self.catalog.parent).mkdir(exist_ok=True, parents=True)
        instance_lock = None
        root_lock = None
        service = None
        try:
            with self._catalog_lock():
                catalog = self._read()
                if catalog is None:
                    catalog = self._provision()
                ((instance, entry),) = catalog.items()
                manifest = path / "config/manifest.json"
                seed = entry.get("initial_manifest")
                if seed is not None and not checked_path(manifest).exists():
                    self._check_initial_contents(provisioning=True)
                    write_json_atomically(manifest, seed, replace=False)
                identity = self._active_identity(instance, entry, path)
                instance_lock = self._instance_lock(instance)
                if identity["initialized"]:
                    settings_present = checked_path(path / "config/settings.json").exists()
                    if settings_present:
                        load_storage_settings(path)
                    ensure_top_level_directories(path)
                    if load_manifest(path) != identity:
                        raise StorageError("RECOVERY_REQUIRED", "Storage manifest changed during startup",
                                           details={"path": str(manifest)})
                    if settings_present:
                        load_storage_settings(path)
                else:
                    for name in ("database", "storage", "runtime"):
                        storage_directory_exists(path / name)
                check_data_root(path)
                root_lock = self._write_lock(path / "runtime/locks/host.lock")
                service = factory(path)
                service.instance_lock = instance_lock
                service.root_lock = root_lock
                instance_lock = root_lock = None
                host_temp = service.workspaces.host_temp
                entry = {**entry, "opened": True, "host_temp": str(host_temp) if host_temp else None}
                entry.pop("initial_manifest", None)
                catalog[instance] = entry
                write_json_atomically(self.catalog, catalog)
                return service
        except BaseException as exc:
            if service is not None:
                try:
                    service.close(startup_failure=True)
                except BaseException:
                    logger.exception("Could not close storage after Data Root startup failed")
                    service.retain_for_cleanup()
                    exc._astrophoto_unclosed_runtime = service
            else:
                unclosed = getattr(exc, "_astrophoto_unclosed_runtime", None)
                if unclosed is not None:
                    unclosed.instance_lock = instance_lock
                    unclosed.root_lock = root_lock
                    instance_lock = root_lock = None
            if root_lock is not None:
                root_lock.release()
            if instance_lock is not None:
                instance_lock.release()
            raise
