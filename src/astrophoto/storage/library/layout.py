"""Resolve the library directory layout and check volume constraints."""

import ctypes
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from filelock import FileLock

from ...core.config.toml import RUNTIME_PREFERENCES_FILENAME, RUNTIME_SYSTEM_FILENAME
from ...core.filesystem.paths import resolve_checked_path, validate_storage_path


@dataclass(frozen=True, slots=True)
class StorageLayout:
    """Resolve library resources relative to a single local root."""

    root: Path
    staging: UUID | None = None

    @property
    def lock(self) -> Path:
        return self.root.with_name(self.root.name + ".lock")

    @property
    def database(self) -> Path:
        """Publish the staged database as a single directory on the same volume."""
        if self.staging is not None:
            return self.root.with_name(f".ap-init-{self.staging}")
        return self.root / "database"

    @property
    def identity(self) -> Path:
        return self.database / "identity.json"

    @property
    def postgres(self) -> Path:
        return self.database / "postgres"

    @property
    def postgres_logs(self) -> Path:
        return self.database / "logs"

    def check_volume(self) -> None:
        """Check volume compatibility before publishing files."""
        path = validate_storage_path(self.root)
        # Reject network mappings before probing any filesystem entry.
        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 6):
            raise ValueError("Expected a local volume")
        resolve_checked_path(path)
        resolve_checked_path(self.lock)


def can_initialize(layout: StorageLayout) -> bool:
    """Allow only an absent root, an empty root or regular bootstrap files."""
    root = resolve_checked_path(layout.root)
    if not root.exists():
        return True
    return all(
        item.name in {RUNTIME_SYSTEM_FILENAME, RUNTIME_PREFERENCES_FILENAME}
        and resolve_checked_path(item).is_file()
        and item.stat().st_nlink == 1
        for item in root.iterdir()
    )


def acquire_root(layout: StorageLayout) -> FileLock:
    """Hold the sibling lock across initialization, use and shutdown."""
    layout.check_volume()
    layout.root.parent.mkdir(parents=True, exist_ok=True)
    layout.check_volume()
    path = layout.lock
    try:
        info = path.stat()
    except FileNotFoundError:
        pass
    else:
        if info.st_nlink != 1 or info.st_size:
            raise ValueError("Unexpected lock file")
    lock = FileLock(path, thread_local=False)
    lock.acquire(timeout=0)
    return lock
