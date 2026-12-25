"""Validate local paths and reject links without hiding Windows-specific rules."""

import stat
from pathlib import Path

from . import local_filesystem_driver

validate_storage_filename = local_filesystem_driver.validate_storage_filename
validate_storage_path = local_filesystem_driver.validate_storage_path


def ensure_no_links(local_storage_path: Path) -> None:
    """Inspect existing ancestors and the leaf. This check does not lock the path.

    Args:
        local_storage_path: Local path whose existing ancestors and leaf are inspected for links or reparse points.
    """
    for inspected_storage_path in (*reversed(local_storage_path.parents), local_storage_path):
        try:
            inspected_stat_record = inspected_storage_path.lstat()
        except FileNotFoundError:
            return
        if stat.S_ISLNK(inspected_stat_record.st_mode) or local_filesystem_driver.is_reparse_point(inspected_stat_record):
            raise ValueError("Links and reparse points are unsupported")


def resolve_checked_path(input_storage_path: str | Path) -> Path:
    """Reject path values that cannot be used safely on the local filesystem.

    Args:
        input_storage_path: Candidate local path to validate as volume-rooted and free of links along existing components.
    """
    local_storage_path = validate_storage_path(input_storage_path)
    ensure_no_links(local_storage_path)
    return local_storage_path


def join_storage_key(storage_root_dir: Path, storage_relative_key: str) -> Path:
    """Join a slash-separated application key without accepting native drive syntax.

    Args:
        storage_root_dir: Local storage root joined only after path validation.
        storage_relative_key: Slash-separated key whose components must each be valid single names.
    """
    if not isinstance(storage_relative_key, str):
        raise ValueError("Expected a relative path")
    relative_key_components = storage_relative_key.split("/")
    for relative_key_component in relative_key_components:
        validate_storage_filename(relative_key_component)
    # Each part is a single name, so no part can redirect or traverse the root.
    resolved_storage_path = validate_storage_path(storage_root_dir).joinpath(*relative_key_components)
    ensure_no_links(resolved_storage_path)
    return resolved_storage_path
