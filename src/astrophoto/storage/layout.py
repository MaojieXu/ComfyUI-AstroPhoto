import ctypes
from dataclasses import dataclass
from pathlib import Path

from ..core.paths import checked_path, validate_path


@dataclass(frozen=True, slots=True)
class StorageLayout:
    root: Path

    @property
    def lock(self) -> Path:
        return self.root.with_name(self.root.name + ".lock")

    @property
    def identity(self) -> Path:
        return self.root / "config" / "identity.json"

    @property
    def database(self) -> Path:
        return self.root / "database" / "astrophoto.sqlite3"

    def check_volume(self) -> None:
        path = validate_path(self.root)
        # Reject network mappings before probing any filesystem entry.
        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 6):
            raise ValueError("Expected a local volume")
        checked_path(path)
        checked_path(self.lock)
