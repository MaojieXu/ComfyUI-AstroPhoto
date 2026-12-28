"""Validate local volume ownership before creating or resolving an extension location."""

import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..core.filesystem import local_filesystem_driver
from ..core.filesystem.operations import read_json_document, write_atomic_json
from ..core.filesystem.paths import ensure_no_links, validate_storage_path
from .media.identity import MediaDirectoryIdentity, read_media_directory_identity

_LOCATION_MARKER_MAX_BYTES = 4096


def inspect_storage_directory(location_root_path: Path) -> MediaDirectoryIdentity:
    """Read stable device and directory numbers only for local folders without redirects.

    Args:
        location_root_path: Absolute path selected by the local user.
    """
    validate_storage_path(location_root_path)
    if not local_filesystem_driver.is_local_storage_volume(location_root_path):
        raise ValueError("Expected a local disk")
    return read_media_directory_identity(location_root_path)


def validate_storage_location_separation(location_root_path: Path, registered_root_paths: tuple[Path, ...]) -> None:
    """Reject overlapping library, cache, backup or work directories.

    Args:
        location_root_path: Proposed location already checked for reparse points.
        registered_root_paths: Protected roots including offline records.
    """
    if any(location_root_path.is_relative_to(existing_root_path) or existing_root_path.is_relative_to(location_root_path)
           for existing_root_path in registered_root_paths):
        raise ValueError("Storage directories overlap")


@dataclass(frozen=True, slots=True)
class StorageLocationBinding:
    """Correlate one path with the library and directory that authorized it."""

    library_instance_id: str
    storage_location_id: int
    location_root_path: Path
    location_directory_identity: MediaDirectoryIdentity

    def _build_location_marker(self) -> dict[str, object]:
        """Keep the owner and location together when a disk changes drive letters."""
        return {"library_instance_id": self.library_instance_id, "storage_location_id": self.storage_location_id}

    def initialize_storage_directory(self) -> None:
        """Claim an empty directory with an exclusive marker before any data writes."""
        if inspect_storage_directory(self.location_root_path) != self.location_directory_identity:
            raise ValueError("Storage directory changed")
        if any(self.location_root_path.iterdir()):
            raise FileExistsError("Expected an empty location")
        write_atomic_json(self.location_root_path / "identity.json", self._build_location_marker(), should_replace_destination=False)
        self.verify_storage_binding()

    def verify_storage_binding(self) -> None:
        """Recheck the physical directory and extension marker without following links."""
        if inspect_storage_directory(self.location_root_path) != self.location_directory_identity:
            raise ValueError("Storage directory changed")
        if self.storage_location_id == 1:
            # The host holds the primary library's root lease and verifies its database identity.
            return
        location_marker_path = self.location_root_path / "identity.json"
        location_marker_stat = ensure_no_links(location_marker_path)
        if not location_marker_stat or not stat.S_ISREG(location_marker_stat.st_mode) or location_marker_stat.st_nlink != 1:
            raise ValueError("Invalid storage marker")
        if read_json_document(location_marker_path, maximum_document_bytes=_LOCATION_MARKER_MAX_BYTES) != self._build_location_marker():
            raise ValueError("Wrong library or location")

    def inspect_location_capacity(
        self, volume_capacities_by_device: dict[int, tuple[int, int]]
    ) -> tuple[Literal["online","offline","mismatch","readonly"], int | None, int | None]:
        """Verify each directory independently and measure each accessible device once.

        Args:
            volume_capacities_by_device: Free and total bytes scoped to this catalog read.
        """
        try:
            self.verify_storage_binding()
            if not os.access(self.location_root_path, os.W_OK):
                return "readonly", None, None
            storage_device_id = self.location_directory_identity.storage_device_id
            if storage_device_id not in volume_capacities_by_device:
                volume_disk_usage = shutil.disk_usage(self.location_root_path)
                volume_capacities_by_device[storage_device_id] = (volume_disk_usage.free, volume_disk_usage.total)
            volume_free_bytes, volume_total_bytes = volume_capacities_by_device[storage_device_id]
            return "online", volume_free_bytes, volume_total_bytes
        except PermissionError:
            return "readonly", None, None
        except OSError:
            return "offline", None, None
        except (ValueError, TypeError):
            return "mismatch", None, None
