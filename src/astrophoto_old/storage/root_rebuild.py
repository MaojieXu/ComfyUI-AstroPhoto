"""Coordinate an entire Data Root backup and fresh initialization."""

import stat
from pathlib import Path

from filelock import FileLock, Timeout

from ..core.config import read_json, sync_directory, write_json_atomically
from ..core.errors import FailureEvidence, StorageError
from ..core.paths import checked_path, rename_noreplace
from .paths import canonicalize_root


def acquire_root_lock(root: Path) -> FileLock:
    """Acquire the same lease for open and reset without reading the Data Root."""
    root = canonicalize_root(root)
    path = checked_path(root.with_name(root.name + ".lock"))
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise StorageError("INVALID_STORAGE_PATH", "Unsafe Data Root coordination lock",
                           diagnostic=FailureEvidence("lock_active_root", "store_path_unsafe"))
    lock = FileLock(path, timeout=0, thread_local=False)
    try:
        lock.acquire()
    except Timeout as exc:
        raise StorageError("STORAGE_BUSY", "The Data Root is in use by another host",
                           diagnostic=FailureEvidence("lock_active_root", "store_lock_held")) from exc
    return lock


def _directory_identity(path: Path) -> list[int] | None:
    try:
        info = checked_path(path).lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(info.st_mode):
        raise StorageError("INVALID_STORAGE_PATH", "Expected a plain Data Root directory",
                           diagnostic=FailureEvidence("backup_data_root", "store_path_unsafe"))
    return [info.st_dev, info.st_ino]


def _next_backup(root: Path) -> int:
    number = 1
    while True:
        candidate = root.with_name(f"{root.name}.backup-{number}")
        try:
            candidate.lstat()
        except FileNotFoundError:
            return number
        number += 1


def rebuild_record_path(root: Path) -> Path:
    """Locate the journal outside the directory that is renamed."""
    return checked_path(root.with_name(root.name + ".reset.json"))


def prepare_rebuild(root: Path, *, start: bool = False, park_log=None) -> Path | None:
    """Back up the old Data Root once and prepare the new root under its lease."""
    record = rebuild_record_path(root)
    try:
        info = record.lstat()
    except FileNotFoundError:
        if not start:
            return None
        original = _directory_identity(root)
        if original is None:
            raise StorageError("RECOVERY_REQUIRED", "The Data Root to back up is missing",
                               diagnostic=FailureEvidence("backup_data_root", "root_not_verified"))
        state = {"number": _next_backup(root), "original": original, "replacement": None}
        write_json_atomically(record, state, replace=False)
    else:
        try:
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("Unsafe rebuild journal")
            state = read_json(record)
            if (type(state["number"]) is not int or state["number"] < 1
                    or not all(isinstance(value, list) and len(value) == 2
                               and all(type(number) is int for number in value)
                               for value in [state["original"], state["replacement"]]
                               if value is not None)
                    or state["original"] is None):
                raise ValueError("Invalid rebuild journal")
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError("RECOVERY_REQUIRED", "The Data Root rebuild journal is invalid",
                               diagnostic=FailureEvidence("backup_data_root", "state_conflict")) from exc

    backup = root.with_name(f"{root.name}.backup-{state['number']}")
    current = _directory_identity(root)
    saved = _directory_identity(backup)
    if saved is None and current == state["original"] and state["replacement"] is None:
        if park_log is not None:
            park_log()
        try:
            rename_noreplace(checked_path(root), checked_path(backup))
            sync_directory(root.parent)
        except OSError as exc:
            busy = getattr(exc, "winerror", None) in {32, 33}
            raise StorageError("STORAGE_BUSY" if busy else "STORAGE_INITIALIZATION_FAILED",
                               "Could not rename the Data Root to its backup",
                               diagnostic=FailureEvidence("backup_data_root", "store_lock_held" if busy else "write_failed")) from exc
        saved, current = _directory_identity(backup), None

    if (saved != state["original"] or current == saved
            or (state["replacement"] is not None and current != state["replacement"])
            or (state["replacement"] is None and current is not None and any(root.iterdir()))):
        raise StorageError("RECOVERY_REQUIRED", "The Data Root or its backup changed during rebuild",
                           diagnostic=FailureEvidence("backup_data_root", "state_conflict"))
    if current is None:
        root.mkdir()
        sync_directory(root.parent)
    if state["replacement"] is None:
        state["replacement"] = _directory_identity(root)
        write_json_atomically(record, state)
    return backup


def complete_rebuild(root: Path) -> None:
    """Remove the journal after the new Data Root has opened successfully."""
    journal = rebuild_record_path(root)
    journal.unlink()
    sync_directory(journal.parent)
