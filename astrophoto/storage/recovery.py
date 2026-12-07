"""Publish initial and restored databases without replacing existing files."""

import logging
import os
import stat
from os import stat_result
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from sqlalchemy import select

from ..core.config import sync_directory, write_json_atomically
from ..core.errors import StorageError
from ..database.manager import SIDECAR_SUFFIXES, DatabaseManager, require_empty_database_target
from ..database.models import Asset
from .config import load_storage_settings
from .initializer import (
    DATABASE_FILE,
    DATABASE_RECOVERY_GUARD,
    acquire_bootstrap_lock,
    load_manifest,
    require_no_database_recovery_guard,
)
from .locations import WorkspaceRegistry
from .paths import checked_path, rename_noreplace
from .workspace_state import STARTUP_UNAVAILABLE, coded

logger = logging.getLogger(__name__)


def bootstrap_database(root: Path, database: DatabaseManager, manifest: dict) -> None:
    require_no_database_recovery_guard(root)
    target = checked_path(database.path)
    instance_id = manifest["instance_id"]
    try:
        identity = target.lstat()
    except FileNotFoundError:
        identity = None

    try:
        if identity is None:
            require_empty_database_target(target)
            with TemporaryDirectory(prefix=".assets-create-", dir=target.parent) as directory:
                staged = DatabaseManager(Path(directory) / target.name)
                try:
                    staged.initialize(instance_id, creating=True)
                finally:
                    staged.engine.dispose()
                require_empty_database_target(staged.path, sidecars_only=True)
                staged_identity = staged.path.stat()
                manifest["bootstrap_database"] = {"device": staged_identity.st_dev, "inode": staged_identity.st_ino}
                write_json_atomically(checked_path(root / "config/manifest.json"), manifest)
                _publish_snapshot(root, staged.path, target, instance_id)
        elif (identity.st_nlink != 1
                or manifest.get("bootstrap_database") != {"device": identity.st_dev, "inode": identity.st_ino}):
            raise StorageError("RECOVERY_REQUIRED", "Cannot verify the database belongs to this initialization",
                               details={"path": str(target)})
        else:
            _verify_database_files(target, identity, details_path=target)
            database.initialize(instance_id, creating=False)
    except FileExistsError as exc:
        raise StorageError("TARGET_NOT_EMPTY", "Database target or sidecar already exists",
                           details={"path": str(target)}) from exc


def recover_database(root: Path, source_path: str | Path) -> None:
    root = checked_path(root)
    source = checked_path(Path(source_path))
    # Acquiring the lock creates runtime/locks, which must not claim an empty root.
    _initialized_manifest(root)
    with acquire_bootstrap_lock(root):
        manifest = _initialized_manifest(root)
        target = checked_path(root / DATABASE_FILE)
        require_no_database_recovery_guard(root)
        try:
            require_empty_database_target(target)
            if not source.is_file() or source.stat().st_nlink != 1:
                raise StorageError("DATABASE_INVALID", "Source database is missing or unsafe")
            database = DatabaseManager(source, read_only=True)
            _stage_and_publish(root, database, target, manifest)
        except FileExistsError as exc:
            raise StorageError("TARGET_NOT_EMPTY", "Database target or sidecar already exists",
                               details={"path": str(target)}) from exc


def _stage_and_publish(root: Path, database: DatabaseManager, target: Path, manifest: dict) -> None:
    instance_id = manifest["instance_id"]
    try:
        database.health(instance_id=instance_id, require_wal=False)
        with database.backup_snapshot(target) as staging:
            snapshot = DatabaseManager(staging, read_only=True)
            try:
                snapshot.health(instance_id=instance_id)
                registry = WorkspaceRegistry(root, instance_id, snapshot)
                registry.verify_restored_bindings()
                _verify_default_workspace(root, registry, manifest)
            finally:
                snapshot.engine.dispose()
            _publish_snapshot(root, staging, target, instance_id)
    finally:
        database.engine.dispose()


def _verify_default_workspace(root: Path, registry: WorkspaceRegistry, manifest: dict) -> None:
    default_id = manifest["initial_workspace_id"]
    if checked_path(root / "config/settings.json").exists():
        default_id = load_storage_settings(root)["workspace"]["default_workspace_id"]
    try:
        registry.require_default_workspace(default_id)
    except StorageError as exc:
        if not coded(exc, STARTUP_UNAVAILABLE):
            raise
        raise StorageError(
            "RECOVERY_REQUIRED", "Database backup cannot verify the default workspace",
            details={"workspace_id": default_id, **(exc.details or {})},
        ) from exc


def _initialized_manifest(root: Path) -> dict:
    manifest = load_manifest(root)
    if not manifest["initialized"]:
        raise StorageError("RECOVERY_REQUIRED", "Cannot restore into an unfinished initialization")
    return manifest


def _publish_snapshot(root: Path, staging: Path, target: Path, instance_id: str) -> None:
    guard = checked_path(root / DATABASE_RECOVERY_GUARD)
    identity = staging.stat()
    write_json_atomically(guard, {"instance_id": instance_id, "device": identity.st_dev, "inode": identity.st_ino},
                          replace=False)
    try:
        require_empty_database_target(target)
        rename_noreplace(staging, target)
    except (OSError, StorageError):
        try:
            guard.unlink()
            sync_directory(guard.parent)
        except OSError:
            logger.exception("Could not clear failed database publication guard")
        raise

    sync_directory(target.parent)
    # Leave every file in place if external activity interrupted publication.
    _verify_database_files(target, identity, details_path=guard)
    guard.unlink()
    sync_directory(guard.parent)


def _verify_database_files(target: Path, identity: stat_result, *, details_path: Path) -> None:
    directory = target.parent.stat()
    published = checked_path(target).stat()
    if (published.st_dev, published.st_ino, published.st_nlink) != (identity.st_dev, identity.st_ino, 1):
        raise StorageError("RECOVERY_REQUIRED", "Published database identity changed", details={"path": str(target)})
    entries = set(map(os.path.normcase, os.listdir(target.parent)))
    if any(os.path.normcase(target.name + suffix) in entries for suffix in SIDECAR_SUFFIXES):
        raise FileExistsError(target)
    current = target.parent.stat()
    # Directory mtimes are not updated for every external file creation on
    # every platform. Check the sidecar paths after the scan as well.
    if any(target.with_name(target.name + suffix).exists() for suffix in SIDECAR_SUFFIXES):
        raise StorageError("RECOVERY_REQUIRED", "Database sidecar appeared during verification",
                           details={"path": str(details_path)})
    if ((directory.st_dev, directory.st_ino, directory.st_mtime_ns)
            != (current.st_dev, current.st_ino, current.st_mtime_ns)):
        raise StorageError("RECOVERY_REQUIRED", "Database directory changed during verification",
                           details={"path": str(details_path)})


def pending_deletion_cleanup(runtime):
    """Count internal deletion markers whose asset is no longer registered."""
    candidates = set()
    directory = checked_path(runtime.root / "runtime")
    if directory.is_dir():
        with os.scandir(directory) as entries:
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
    if not candidates:
        return 0
    with runtime.db.session(transaction="read") as session:
        existing = set(session.scalars(select(Asset.id).where(Asset.id.in_(candidates))))
    return len(candidates - existing)
