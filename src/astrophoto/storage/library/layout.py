"""Resolve library resources relative to one local storage root."""

import os
import stat
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from filelock import FileLock

from ...core.config.toml import RUNTIME_PREFERENCES_FILENAME, RUNTIME_SYSTEM_FILENAME
from ...core.filesystem import local_filesystem_driver
from ...core.filesystem.paths import ensure_no_links, validate_storage_path

_BOOTSTRAP_SETTINGS_FILENAMES = frozenset({RUNTIME_SYSTEM_FILENAME, RUNTIME_PREFERENCES_FILENAME})


@dataclass(frozen=True, slots=True)
class LibraryStorageLayout:
    """Resolve library resources relative to one local storage root."""

    library_root_path: Path
    staging_instance_identifier: UUID | None = None

    @property
    def library_lock_path(self) -> Path:
        """Return the sibling lock path protecting the library root."""
        return self.library_root_path.with_name(self.library_root_path.name + ".lock")

    @property
    def database_directory_path(self) -> Path:
        """Return the staging directory during creation and the published database path otherwise."""
        if self.staging_instance_identifier is not None:
            return self.library_root_path.with_name(f".ap-init-{self.staging_instance_identifier}")
        return self.library_root_path / "database"

    @property
    def identity_document_path(self) -> Path:
        """Return the library identity document inside the database directory."""
        return self.database_directory_path / "identity.json"

    @property
    def postgres_data_directory(self) -> Path:
        """Return the PostgreSQL data directory inside the database directory."""
        return self.database_directory_path / "postgres"

    @property
    def postgres_logs_directory(self) -> Path:
        """Return the PostgreSQL log directory inside the database directory."""
        return self.database_directory_path / "logs"

    def validate_library_storage_volume(self) -> os.stat_result | None:
        """Check drive type before probing the library root and its sibling lock for links."""
        validated_root_path = validate_storage_path(self.library_root_path)
        if not local_filesystem_driver.is_local_storage_volume(validated_root_path):
            raise ValueError("Expected a local volume")
        ensure_no_links(validated_root_path)
        return ensure_no_links(validate_storage_path(self.library_lock_path))


def can_initialize_library(library_storage_layout: LibraryStorageLayout) -> bool:
    """Allow only an absent root, an empty root or unshared bootstrap settings files.

    Args:
        library_storage_layout: Layout whose library root may be initialized.
    """
    library_root_path = validate_storage_path(library_storage_layout.library_root_path)
    if ensure_no_links(library_root_path) is None:
        return True
    for root_entry_path in library_root_path.iterdir():
        if root_entry_path.name not in _BOOTSTRAP_SETTINGS_FILENAMES:
            return False
        settings_file_stat = ensure_no_links(root_entry_path)
        if settings_file_stat is None or not stat.S_ISREG(settings_file_stat.st_mode) or settings_file_stat.st_nlink != 1:
            return False
    return True


def acquire_library_lock(library_storage_layout: LibraryStorageLayout) -> FileLock:
    """Acquire the non-blocking sibling lock for one library root.

    Args:
        library_storage_layout: Layout selecting the root and its sibling lock path.

    Returns:
        The held file lock protecting library publication and use.
    """
    existing_lock_stat = library_storage_layout.validate_library_storage_volume()
    library_lock_path = library_storage_layout.library_lock_path
    library_parent_directory = library_storage_layout.library_root_path.parent
    if not library_parent_directory.exists():
        library_parent_directory.mkdir(parents=True, exist_ok=True)
        existing_lock_stat = ensure_no_links(library_lock_path)
    if existing_lock_stat is not None and (existing_lock_stat.st_nlink != 1 or existing_lock_stat.st_size):
        raise ValueError("Unexpected lock file")
    library_root_lock = FileLock(library_lock_path, thread_local=False)
    library_root_lock.acquire(timeout=0)
    return library_root_lock
