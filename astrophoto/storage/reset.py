"""Verify a backup of settings and the asset database, then rebuild them.

The managed storage workspace stays in place: media is never moved or deleted.
A reset journal in ``runtime/reset.json`` makes an interrupted reset resumable;
repeating the request continues from the journal instead of starting over.
"""

from __future__ import annotations

import hashlib
import logging
import os
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select

from ..core.config import read_json, sync_directory, write_json_atomically
from ..core.errors import FailureEvidence, StorageError
from ..database.manager import SIDECAR_SUFFIXES, DatabaseManager, require_empty_database_target
from ..database.models import StorageLocation, StorageOperation
from .config import load_storage_settings
from ..system.log_store import drop_reset, guard_reset, restore_reset, stage_reset
from .initializer import (
    DATABASE_FILE, DATABASE_RECOVERY_GUARD, DEFAULT_CACHE, DEFAULT_CACHE_LIMIT_GIB, WORKSPACE_MARKER,
    claim_directory, load_manifest, marker_matches,
    require_no_database_recovery_guard,
)
from .layout import DEFAULT_LAYOUT
from .locations import TERMINAL, WORKSPACE_DIRS, WorkspaceRegistry, check_idle_workspace_writes
from .paths import canonicalize_root, checked_path, ensure_local_volume, rename_noreplace, system_roots

RESET_MARKER = Path("runtime/reset.json")
SETTINGS_FILE = Path("config/settings.json")
BACKUP_DIRECTORY = Path("runtime/reset-backups")
DEFAULT_BACKUP_FOLDER = "AstroPhoto Backups"
_UNREADABLE_DATABASE_CODES = {"DATABASE_INVALID", "DEV_SCHEMA_RESET_REQUIRED", "WAL_UNAVAILABLE",
                               "RECOVERY_REQUIRED", "STORAGE_UNAVAILABLE"}
_STAGES = {"moving", "rebuilding"}

ResetStep = Literal["preparing", "backing_up", "verifying", "rebuilding", "reopening", "completed", "failed"]

logger = logging.getLogger(__name__)


def require_idle(storage) -> None:
    """Refuse a reset while the live database still has active work."""
    with storage.db.session() as session:
        check_idle_workspace_writes(session)
        active = list(session.scalars(select(StorageOperation)
                                      .where(StorageOperation.kind == "import", StorageOperation.phase.not_in(TERMINAL))
                                      .order_by(StorageOperation.id).limit(100)))
    if active:
        raise StorageError("STORAGE_BUSY", "Finish or recover active storage jobs before resetting",
                           details={"active_operations": [
                               {"id": row.id, "kind": row.kind, "phase": row.phase} for row in active]},
                           diagnostic=FailureEvidence("reset_storage", "state_conflict"))


def recovery_hints(root: Path) -> dict:
    """Describe a Data Root that cannot be opened right now.

    ``database_recovery_available`` is true only when the restore route can act
    immediately: the database and its sidecars are absent, the settings file is
    valid or safely absent, the manifest is initialized, and neither a database
    recovery guard nor a reset journal is pending.
    """
    _, config = _settings_state(root)
    return {
        "config_invalid": config == "invalid",
        "database_recovery_available": config != "invalid" and _database_absent(root)
        and _missing(root / DATABASE_RECOVERY_GUARD) and _missing(root / RESET_MARKER)
        and _initialized(root),
    }


def load_reset(root: Path) -> dict | None:
    """Return the recorded reset that still has to be finished."""
    path = _marker_path(root)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise StorageError("RECOVERY_REQUIRED", "Unsafe reset recovery record", details={"path": str(path)})
    try:
        marker = read_json(path)
    except (OSError, ValueError) as exc:
        raise StorageError("RECOVERY_REQUIRED", "Reset recovery record cannot be read",
                           details={"path": str(path)}) from exc
    _validate_marker(root, marker, path)
    return marker


def complete_pending_reset(root: Path) -> None:
    """Drop the journal once a committed reset reopened successfully."""
    if load_reset(root) is not None:
        _clear_marker(root)


def committed_reset(root: Path, marker: dict | None = None) -> dict | None:
    """Return the journal only when its rebuild finished and can reopen as is.

    A committed rebuild proves its own artifacts: the moved backups are intact,
    the settings and the database belong to this journal, and the database
    registers the kept workspace. The check only reads files.
    """
    marker = load_reset(root) if marker is None else marker
    if marker is None or marker["stage"] != "rebuilding":
        return None
    try:
        _verify_backup(root, marker)
        instance = load_manifest(root)["instance_id"]
        workspace = marker["workspace"]
        if not _workspace_matches(instance, workspace["id"], Path(workspace["path"])):
            return None
        if not _workspace_dirs_ready(Path(workspace["path"])):
            return None
        settings = load_storage_settings(root)
        if settings["revision"] != 0 or settings["workspace"]["default_workspace_id"] != workspace["id"]:
            return None
        for relative in (SETTINGS_FILE.as_posix(), DATABASE_FILE.as_posix()):
            recorded = marker["created_identities"].get(relative)
            info = _file_state(checked_path(root / relative))
            if recorded is None or info is None or [info.st_dev, info.st_ino] != recorded:
                return None
        _verify_created_database(checked_path(root / DATABASE_FILE), instance, workspace)
    except (StorageError, OSError):
        return None
    return marker


def reset_storage(root: Path, *, backup_directory: str | Path | None = None, backup_id: str | None = None,
                  progress=None) -> dict:
    """Reset settings and the database of an initialized Data Root.

    ``progress`` is called as ``progress(step, moved_relative)`` to report the
    reset steps and every file moved into the backup.
    """
    root = canonicalize_root(root)
    manifest = load_manifest(root)
    if not manifest["initialized"]:
        raise StorageError("RECOVERY_REQUIRED", "Cannot reset before storage initialization")
    require_no_database_recovery_guard(root)
    with guard_reset(root):
        return _reset_guarded(root, manifest, backup_directory, backup_id, progress)


def _reset_guarded(root: Path, manifest: dict, backup_directory: str | Path | None,
                   backup_id: str | None, progress) -> dict:
    instance = manifest["instance_id"]
    marker = load_reset(root)
    try:
        if marker is None:
            parent = (_default_backup_parent(root) if backup_directory is None
                      else _backup_parent(root, backup_directory))
            settings, _ = _settings_state(root)
            database_state, locations = _database_state(root, instance)
            workspace = _resolve_workspace(root, instance, settings, locations, database_state)
            marker = _new_marker(root, instance, workspace, _reset_files(root), parent, backup_id)
            _save_marker(root, marker)
        else:
            if marker["instance_id"] != instance:
                raise StorageError("RECOVERY_REQUIRED", "Reset recovery record belongs to another instance",
                                   details={"path": str(_marker_path(root))})
            workspace = marker["workspace"]
        if marker["format_version"] == 2:
            _prepare_copy_backup(root, marker, backup_directory, backup_id, progress)
        elif backup_directory is not None or backup_id is not None:
            raise StorageError("RECOVERY_REQUIRED", "Resume the existing rebuild with its recorded backup")
        if marker["format_version"] == 1 and marker["stage"] == "moving":
            _move_pending(root, marker, progress)
            marker["stage"] = "rebuilding"
            _save_marker(root, marker)
            _verify_moved(root, marker)
        else:
            _verify_backup(root, marker)
        _report(progress, "rebuilding")
        staged = stage_reset(root)
        try:
            _rebuild(root, manifest, workspace, marker)
        except BaseException:
            restore_reset(root)
            raise
        if staged:
            try:
                drop_reset(root)
            except OSError as exc:
                raise StorageError(
                    "DIAGNOSTICS_UNAVAILABLE",
                    "The rebuilt library is ready but the previous diagnostic history could not be removed",
                    details={"stage": "cleanup_diagnostics", "staged": staged},
                ) from exc
        return {"backup_path": marker["backup"], "moved": list(marker["moved"]), "workspace": workspace}
    except StorageError as exc:
        details = dict(exc.details or {})
        for key, value in recovery_hints(root).items():
            details.setdefault(key, value)
        if marker is not None:
            details.setdefault("backup_path", marker["backup"])
            details.setdefault("moved", list(marker["moved"]))
        raise StorageError(exc.code, str(exc), details=details) from exc


def _marker_path(root: Path) -> Path:
    return checked_path(root / RESET_MARKER)


def _settings_state(root: Path) -> tuple[dict | None, str]:
    """Return the settings and whether they are valid, missing or invalid."""
    try:
        return load_storage_settings(root), "valid"
    except StorageError:
        pass
    try:
        checked_path(root / SETTINGS_FILE).lstat()
    except FileNotFoundError:
        return None, "missing"
    except (OSError, StorageError):
        return None, "invalid"
    return None, "invalid"


def _missing(path: Path) -> bool:
    try:
        checked_path(path).lstat()
    except FileNotFoundError:
        return True
    except (OSError, StorageError):
        return False
    return False


def _database_absent(root: Path) -> bool:
    target = str(root / DATABASE_FILE)
    return all(_missing(Path(target + suffix)) for suffix in ("", *SIDECAR_SUFFIXES))


def _initialized(root: Path) -> bool:
    try:
        return load_manifest(root)["initialized"]
    except StorageError:
        return False


def _validate_marker(root: Path, marker: dict, path: Path) -> None:
    try:
        backup = Path(marker["backup"])
        version = marker["format_version"]
        if version == 1:
            valid_target = backup.parent == root / BACKUP_DIRECTORY
        else:
            digests = marker["digests"]
            valid_target = (
                backup.parent == Path(marker["backup_parent"])
                and backup.name == "AstroPhoto-backup-" + str(UUID(marker["backup_id"]))
                and isinstance(digests, dict)
                and set(digests) == set(marker["files"])
                and all(isinstance(value, str) and len(value) == 64
                        and all(char in "0123456789abcdef" for char in value) for value in digests.values())
                and marker["backup_identity"] is not None
                and _identity(marker["backup_identity"])
            )
        workspace = marker["workspace"]
        identities = marker["identities"]
        created = marker["created_identities"]
        if (version not in {1, 2} or marker["stage"] not in (_STAGES | {"copying"} if version == 2 else _STAGES)
                or str(UUID(marker["instance_id"])) != marker["instance_id"]
                or not backup.is_absolute() or not valid_target
                or not isinstance(marker["files"], list) or not isinstance(marker["moved"], list)
                or not set(marker["files"]) <= _allowed_files()
                or not set(marker["moved"]) <= set(marker["files"])
                or not all(_safe_relative(item) for item in marker["files"])
                or not isinstance(marker["created"], list) or not set(marker["created"]) <= _allowed_files()
                or not isinstance(identities, dict) or not set(identities) <= set(marker["moved"])
                or not all(_identity(value) for value in identities.values())
                or not isinstance(created, dict) or not set(created) <= set(marker["created"])
                or not all(_identity(value) for value in created.values())
                or str(UUID(workspace["id"])) != workspace["id"]
                or type(workspace.get("new", False)) is not bool
                or (workspace.get("new") and Path(workspace["path"]) != _new_workspace_path(root, workspace["id"]))
                or not isinstance(workspace["name"], str) or not workspace["name"]
                or not Path(workspace["path"]).is_absolute()):
            raise ValueError("Invalid reset recovery record")
    except (AttributeError, KeyError, TypeError, ValueError, StorageError) as exc:
        raise StorageError("RECOVERY_REQUIRED", "Invalid reset recovery record",
                           details={"path": str(path)}) from exc


def _identity(value) -> bool:
    return value is None or (isinstance(value, list) and len(value) == 2
                             and all(type(item) is int and item >= 0 for item in value))


def _safe_relative(value) -> bool:
    return (isinstance(value, str) and value and not Path(value).is_absolute()
            and ".." not in Path(value).parts)


def _allowed_files() -> set[str]:
    database = DATABASE_FILE.as_posix()
    return {SETTINGS_FILE.as_posix(), database, *(database + suffix for suffix in SIDECAR_SUFFIXES)}


def _database_state(root: Path, instance: str) -> tuple[str, list]:
    path = checked_path(root / DATABASE_FILE)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "missing", []
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise StorageError("INVALID_STORAGE_PATH", "Asset database is unsafe", details={"path": str(path)})
    database = DatabaseManager(path, read_only=True)
    try:
        database.health(instance_id=instance)
        with database.session() as session:
            return "healthy", list(session.scalars(select(StorageLocation).order_by(StorageLocation.id)))
    except StorageError as exc:
        if exc.code not in _UNREADABLE_DATABASE_CODES:
            raise
        return "invalid", []
    finally:
        database.engine.dispose()


def _new_workspace_path(root: Path, workspace_id: str) -> Path:
    return checked_path(root / "storage-recovery" / f"Local-{workspace_id}")


def _resolve_workspace(root, instance, settings, locations, database_state) -> dict:
    preferred = settings["workspace"]["default_workspace_id"] if settings is not None else None
    try:
        if database_state == "healthy":
            row = next((row for row in locations if row.id == preferred), None)
            if preferred is None and len(locations) == 1:
                row = locations[0]
            if row is not None:
                path = canonicalize_root(row.root_path)
                if _workspace_matches(instance, row.id, path):
                    return {"id": row.id, "name": row.name, "path": str(path)}
        elif preferred is not None:
            path = _workspace_evidence(root, preferred)
            if path is not None and _workspace_matches(instance, preferred, path):
                return {"id": preferred, "name": _workspace_name(root, path), "path": str(path)}
    except StorageError as exc:
        if exc.code not in {"INVALID_STORAGE_PATH", "RECOVERY_REQUIRED"}:
            raise

    workspace_id = str(uuid4())
    return {"id": workspace_id, "name": "Local", "path": str(_new_workspace_path(root, workspace_id)), "new": True}

def _workspace_matches(instance, workspace_id, path) -> bool:
    identity = {"format_version": 1, "instance_id": instance, "workspace_id": workspace_id}
    return path.is_dir() and marker_matches(path, WORKSPACE_MARKER, identity)


def _workspace_dirs_ready(path: Path) -> bool:
    return all(checked_path(path / part).is_dir() for part in WORKSPACE_DIRS)


def _workspace_evidence(root, workspace_id) -> Path | None:
    path = checked_path(root / "runtime" / f"workspace-{workspace_id}.json")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise StorageError("RECOVERY_REQUIRED", "Unsafe workspace location record", details={"path": str(path)})
    try:
        recorded = read_json(path)
        return canonicalize_root(recorded["path"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise StorageError("RECOVERY_REQUIRED", "Invalid workspace location record",
                           details={"path": str(path)}) from exc


def _workspace_name(root: Path, path: Path) -> str:
    return "Local" if path == root / "storage" else path.name


def _reset_files(root: Path) -> list[str]:
    files = []
    for relative in (SETTINGS_FILE, DATABASE_FILE,
                     *(Path(str(DATABASE_FILE) + suffix) for suffix in SIDECAR_SUFFIXES)):
        if _file_state(root / relative) is not None:
            files.append(relative.as_posix())
    return files


def _file_state(path: Path) -> os.stat_result | None:
    try:
        info = checked_path(path).lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise StorageError("RECOVERY_REQUIRED", "Unsafe file in the reset scope", details={"path": str(path)})
    return info


def _backup_parent(root: Path, selected: str | Path) -> Path:
    parent = checked_path(selected).resolve()
    checked_path(parent)
    ensure_local_volume(parent)
    if not parent.is_dir() or parent.is_relative_to(root) or any(parent.is_relative_to(path) for path in system_roots()):
        raise StorageError("INVALID_STORAGE_PATH", "Choose an existing backup folder outside the data directory",
                           details={"path": str(parent)})
    return parent


def _default_backup_parent(root: Path) -> Path:
    home = _backup_parent(root, root.parent)
    directory = checked_path(home / DEFAULT_BACKUP_FOLDER)
    try:
        directory.mkdir(mode=0o700)
    except FileExistsError:
        pass  # The existing directory must pass the same path checks as a selected one.
    except OSError as exc:
        raise StorageError("INVALID_STORAGE_PATH", "Cannot create the default backup directory",
                           details={"path": str(directory)}) from exc
    else:
        sync_directory(home)
    return _backup_parent(root, directory)


def _directory_identity(path: Path) -> list[int]:
    info = checked_path(path).lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise StorageError("INVALID_STORAGE_PATH", "Expected a backup directory", details={"path": str(path)})
    return [info.st_dev, info.st_ino]


def _backup_available(marker: dict) -> bool:
    try:
        identity = _directory_identity(Path(marker["backup"]))
        return marker["format_version"] == 1 or identity == marker["backup_identity"]
    except (OSError, StorageError):
        return False


def reset_backup_status(marker: dict) -> dict:
    available = _backup_available(marker)
    return {"pending": True, "backup_available": available,
            "backup_reselect": not available and marker["format_version"] == 2 and marker["stage"] == "copying"}


def _choose_backup(marker: dict, parent: Path, backup_id: str | None) -> None:
    backup_id = str(UUID(backup_id)) if backup_id is not None else str(uuid4())
    backup = checked_path(parent / ("AstroPhoto-backup-" + backup_id))
    try:
        backup.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise StorageError("TARGET_NOT_EMPTY", "The backup folder already exists", details={"path": str(backup)}) from exc
    sync_directory(parent)
    marker.update(backup=str(backup), backup_parent=str(parent), backup_id=backup_id,
                  backup_identity=_directory_identity(backup), moved=[])


def _digest(path: Path) -> str:
    before = _file_state(path)
    if before is None:
        raise StorageError("RECOVERY_REQUIRED", "A reset file is missing", details={"path": str(path)})
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    after = _file_state(path)
    if after is None or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
    ):
        raise StorageError("RECOVERY_REQUIRED", "A reset file changed while being read", details={"path": str(path)})
    return digest


def _check_digest(path: Path, expected: str) -> None:
    if _digest(path) != expected:
        raise StorageError("RECOVERY_REQUIRED", "The reset file does not match its saved checksum",
                           details={"path": str(path)})


def _new_marker(root, instance, workspace, files, parent, backup_id) -> dict:
    marker = {"format_version": 2, "instance_id": instance, "stage": "copying",
              "files": files, "created": [], "created_identities": {}, "identities": {},
              "digests": {relative: _digest(root / relative) for relative in files}, "workspace": workspace}
    _choose_backup(marker, parent, backup_id)
    return marker


def _prepare_copy_backup(root: Path, marker: dict, selected, backup_id, progress) -> None:
    if _backup_available(marker):
        if ((selected is not None and _backup_parent(root, selected) != Path(marker["backup_parent"]))
                or (backup_id is not None and backup_id != marker["backup_id"])):
            raise StorageError("RECOVERY_REQUIRED", "Resume using the available backup location")
    else:
        if marker["stage"] != "copying" or selected is None:
            raise StorageError("RECOVERY_REQUIRED", "The original backup location is unavailable",
                               details={"path": marker["backup"]})
        # Originals are still authoritative only before the cutover.
        _verify_originals(root, marker, allow_missing=False)
        _choose_backup(marker, _backup_parent(root, selected), backup_id)
        _save_marker(root, marker)
    if marker["stage"] == "copying":
        _verify_originals(root, marker, allow_missing=False)
        total = sum(checked_path(root / relative).stat().st_size for relative in marker["files"])
        copied = 0
        _report(progress, "backing_up", copied_bytes=copied, total_bytes=total)
        for relative in marker["files"]:
            destination = checked_path(Path(marker["backup"]) / relative)
            expected = marker["digests"][relative]
            if _file_state(destination) is None:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(prefix=".copy-", dir=destination.parent) as staging:
                    staged = Path(staging) / destination.name
                    with checked_path(root / relative).open("rb") as source, staged.open("xb") as output:
                        written = 0
                        while chunk := source.read(1024 * 1024):
                            output.write(chunk)
                            written += len(chunk)
                            _report(progress, "backing_up", copied_bytes=copied + written, total_bytes=total)
                        output.flush()
                        os.fsync(output.fileno())
                    _check_digest(staged, expected)
                    rename_noreplace(staged, destination)
                sync_directory(destination.parent)
            _check_digest(destination, expected)
            copied += destination.stat().st_size
            if relative not in marker["moved"]:
                marker["moved"].append(relative)
                _save_marker(root, marker)
            _report(progress, "backing_up", relative, copied_bytes=copied, total_bytes=total)
        _report(progress, "verifying")
        _verify_backup(root, marker)
        _verify_originals(root, marker, allow_missing=False)
        marker["stage"] = "moving"
        _save_marker(root, marker)
    if marker["stage"] == "moving":
        _report(progress, "verifying")
        _verify_backup(root, marker)
        _verify_originals(root, marker, allow_missing=True)
        for relative in marker["files"]:
            original = checked_path(root / relative)
            if _file_state(original) is not None:
                if not _backup_available(marker):
                    raise StorageError("RECOVERY_REQUIRED", "The original backup location is unavailable",
                                       details={"path": marker["backup"]})
                _check_digest(checked_path(Path(marker["backup"]) / relative), marker["digests"][relative])
                _check_digest(original, marker["digests"][relative])
                original.unlink()
                sync_directory(original.parent)
        marker["stage"] = "rebuilding"
        _save_marker(root, marker)
    _verify_backup(root, marker)


def _verify_originals(root: Path, marker: dict, *, allow_missing: bool) -> None:
    existing = set(_reset_files(root))
    expected = set(marker["files"])
    if existing - expected or (not allow_missing and existing != expected):
        raise StorageError("RECOVERY_REQUIRED", "The original reset files no longer match the saved file list")
    for relative in existing:
        _check_digest(checked_path(root / relative), marker["digests"][relative])


def _save_marker(root: Path, marker: dict) -> None:
    write_json_atomically(_marker_path(root), marker)


def _clear_marker(root: Path) -> None:
    path = _marker_path(root)
    try:
        path.unlink()
    except FileNotFoundError:
        return
    sync_directory(path.parent)


def _move_pending(root: Path, marker: dict, progress=None) -> None:
    backup = checked_path(Path(marker["backup"]))
    try:
        pending = [item for item in marker["files"] if item not in marker["moved"]]
        if pending:
            _report(progress, "backing_up")
        for relative in pending:
            source = checked_path(root / relative)
            destination = checked_path(backup / relative)
            source_exists = _file_state(source) is not None
            destination_exists = _file_state(destination) is not None
            if source_exists and destination_exists:
                raise StorageError("RECOVERY_REQUIRED", "Both the original and backed up reset file exist",
                                   details={"path": str(source), "backup": str(destination)})
            if destination_exists:
                _mark_moved(root, marker, relative, destination)
                continue
            if not source_exists:
                raise StorageError("RECOVERY_REQUIRED", "A recorded reset file is missing",
                                   details={"path": str(source), "backup": str(destination)})
            destination.parent.mkdir(parents=True, exist_ok=True)
            rename_noreplace(source, destination)
            sync_directory(source.parent)
            sync_directory(destination.parent)
            _mark_moved(root, marker, relative, destination)
            _report(progress, "backing_up", relative)
    except BaseException:
        _restore_moved(root, marker)
        raise


def _mark_moved(root: Path, marker: dict, relative: str, destination: Path) -> None:
    info = _file_state(destination)
    if info is None:
        raise StorageError("RECOVERY_REQUIRED", "A backed up reset file disappeared",
                           details={"path": str(destination), "backup": marker["backup"]})
    marker["identities"][relative] = [info.st_dev, info.st_ino]
    if relative not in marker["moved"]:
        marker["moved"].append(relative)
    _save_marker(root, marker)


def _verify_backup(root: Path, marker: dict) -> None:
    """Require every moved file to be accounted for and unchanged in the backup."""
    backup = checked_path(Path(marker["backup"]))
    if not _backup_available(marker):
        raise StorageError("RECOVERY_REQUIRED", "The original backup location is unavailable",
                           details={"path": str(backup)})
    if sorted(marker["moved"]) != sorted(marker["files"]):
        raise StorageError("RECOVERY_REQUIRED", "The reset journal does not account for every file",
                           details={"path": str(_marker_path(root)), "backup": str(backup)})
    for relative in marker["moved"]:
        destination = checked_path(backup / relative)
        info = _file_state(destination)
        if info is None:
            raise StorageError("RECOVERY_REQUIRED",
                               "A reset backup file is missing. Restore it from the backup before resetting again.",
                               details={"path": str(destination), "backup": str(backup)})
        if marker["format_version"] == 2:
            _check_digest(destination, marker["digests"][relative])
            continue
        recorded = marker["identities"].get(relative)
        if recorded is not None and [info.st_dev, info.st_ino] != recorded:
            raise StorageError("RECOVERY_REQUIRED",
                               "A reset backup file changed after it was moved. Restore the original backup "
                               "before resetting again.",
                               details={"path": str(destination), "backup": str(backup)})


def _verify_moved(root: Path, marker: dict) -> None:
    """Also require that no moved file is still in place right after the move."""
    _verify_backup(root, marker)
    backup = Path(marker["backup"])
    for relative in marker["moved"]:
        source = checked_path(root / relative)
        if _file_state(source) is not None:
            raise StorageError("RECOVERY_REQUIRED",
                               "A file recorded as backed up is still in the Data Root. Restore the reset backup "
                               "or remove the file before resetting again.",
                               details={"path": str(source), "backup": str(backup)})


def _restore_moved(root: Path, marker: dict) -> None:
    try:
        for relative in reversed(list(marker["moved"])):
            source = checked_path(root / relative)
            destination = checked_path(Path(marker["backup"]) / relative)
            if _file_state(destination) is None:
                continue
            if _file_state(source) is not None:
                raise StorageError("RECOVERY_REQUIRED", "Cannot restore a reset file because both copies exist",
                                   details={"path": str(source), "backup": str(destination)})
            source.parent.mkdir(parents=True, exist_ok=True)
            rename_noreplace(destination, source)
            sync_directory(source.parent)
            sync_directory(destination.parent)
            marker["moved"].remove(relative)
            marker["identities"].pop(relative, None)
            _save_marker(root, marker)
        if not marker["moved"]:
            _clear_marker(root)
    except Exception:
        logger.exception("Could not restore files moved by a failed AstroPhoto reset")


def _rebuild(root: Path, manifest: dict, workspace: dict, marker: dict) -> None:
    instance = manifest["instance_id"]
    path = Path(workspace["path"])
    if workspace.get("new"):
        DEFAULT_LAYOUT.prepare(root, "storage_recovery")
        claim_directory(path, WORKSPACE_MARKER,
                        {"format_version": 1, "instance_id": instance, "workspace_id": workspace["id"]})
    if not _workspace_matches(instance, workspace["id"], path):
        raise StorageError("RECOVERY_REQUIRED", "The retained storage workspace identity cannot be verified",
                           details={"workspace_id": workspace["id"], "path": str(path)})
    _rebuild_settings(root, workspace, marker)
    _rebuild_database(root, instance, workspace, marker)
    for part in WORKSPACE_DIRS:
        directory = checked_path(path / part)
        if not directory.exists():
            directory.mkdir()
        elif not directory.is_dir():
            raise StorageError("RECOVERY_REQUIRED", "Expected a storage workspace directory",
                               details={"path": str(directory)})


def _rebuild_settings(root: Path, workspace: dict, marker: dict) -> None:
    settings_path = checked_path(root / SETTINGS_FILE)
    info = _file_state(settings_path)
    if info is None:
        settings = {
            "schema_version": 1, "revision": 0,
            "workspace": {"default_workspace_id": workspace["id"], "write_policy": "default"},
            "cache": {"path": str(root / DEFAULT_CACHE), "max_size_gb": DEFAULT_CACHE_LIMIT_GIB},
        }
        write_json_atomically(settings_path, settings, replace=False)
        info = _file_state(settings_path)
    else:
        current = load_storage_settings(root)
        if current["revision"] != 0 or current["workspace"]["default_workspace_id"] != workspace["id"]:
            raise StorageError("RECOVERY_REQUIRED",
                               "The settings created by this reset cannot be verified. Remove them and reset again.",
                               details={"path": str(settings_path)})
    _mark_created(root, marker, SETTINGS_FILE.as_posix(), [info.st_dev, info.st_ino])


def _rebuild_database(root: Path, instance: str, workspace: dict, marker: dict) -> None:
    target = checked_path(root / DATABASE_FILE)
    info = _file_state(target)
    if info is None:
        _publish_database(root, instance, workspace, marker)
        return
    recorded = marker["created_identities"].get(DATABASE_FILE.as_posix())
    if recorded is not None and [info.st_dev, info.st_ino] != recorded:
        raise StorageError(
            "RECOVERY_REQUIRED",
            "A different asset database replaced the one this reset created. Move the database aside and "
            "reset again, or restore it from the reset backup.",
            details={"path": str(target), "backup": marker["backup"]},
        )
    _verify_created_database(target, instance, workspace)
    _mark_created(root, marker, DATABASE_FILE.as_posix(), [info.st_dev, info.st_ino])


def _publish_database(root: Path, instance: str, workspace: dict, marker: dict) -> None:
    target = checked_path(root / DATABASE_FILE)
    require_empty_database_target(target)
    with TemporaryDirectory(prefix=".assets-reset-", dir=target.parent) as directory:
        staged = Path(directory) / target.name
        database = DatabaseManager(staged)
        try:
            database.initialize(instance, creating=True)
            if workspace.get("new"):
                registry = WorkspaceRegistry(root, instance, database)
                registry.record_evidence(workspace["id"], Path(workspace["path"]))
            with database.session() as session:
                session.add(StorageLocation(id=workspace["id"], name=workspace["name"], root_path=workspace["path"],
                                            canonical_root=os.path.normcase(workspace["path"]),
                                            enabled=True, revision=0))
        finally:
            database.engine.dispose()
        try:
            require_empty_database_target(target)
            rename_noreplace(staged, target)
        except FileExistsError as exc:
            raise StorageError("TARGET_NOT_EMPTY", "Database target or sidecar already exists",
                               details={"path": str(target)}) from exc
    sync_directory(target.parent)
    _verify_created_database(target, instance, workspace)
    info = _file_state(target)
    _mark_created(root, marker, DATABASE_FILE.as_posix(), [info.st_dev, info.st_ino])


def _mark_created(root: Path, marker: dict, relative: str, identity: list[int]) -> None:
    if relative not in marker["created"]:
        marker["created"].append(relative)
    marker["created_identities"][relative] = identity
    _save_marker(root, marker)


def _verify_created_database(path: Path, instance: str, workspace: dict) -> None:
    database = DatabaseManager(path, read_only=True)
    try:
        database.health(instance_id=instance)
        with database.session() as session:
            rows = list(session.scalars(select(StorageLocation)))
    finally:
        database.engine.dispose()
    if (len(rows) != 1 or rows[0].id != workspace["id"]
            or canonicalize_root(rows[0].root_path) != Path(workspace["path"])):
        raise StorageError("RECOVERY_REQUIRED",
                           "The asset database does not register the kept workspace. Move it aside and reset again.",
                           details={"path": str(path), "workspace_id": workspace["id"]})


def _report(progress, step: ResetStep, moved: str | None = None, **metrics: int) -> None:
    if progress is not None:
        progress(step, moved, **metrics)
