"""Validate local paths and reject links without hiding Windows-specific rules."""

import os
import stat
from pathlib import Path

from . import local_filesystem_driver

validate_storage_filename = local_filesystem_driver.validate_storage_filename
validate_storage_path = local_filesystem_driver.validate_storage_path


def ensure_non_link_entry(storage_entry_stat: os.stat_result) -> None:
    """Reject symbolic links and Windows reparse points using the caller's lstat result.

    Args:
        storage_entry_stat: Metadata read without following the entry.
    """
    if stat.S_ISLNK(storage_entry_stat.st_mode) or local_filesystem_driver.is_reparse_point(storage_entry_stat):
        raise ValueError("Links and reparse points are unsupported")


def ensure_no_links(local_storage_path: Path) -> os.stat_result | None:
    """Inspect existing ancestors and the leaf. This check does not lock the path.

    Args:
        local_storage_path: Local path whose existing ancestors and leaf are inspected for links or reparse points.

    Returns:
        The checked leaf metadata, or None if any component was absent.
    """
    for inspected_storage_path in (*reversed(local_storage_path.parents), local_storage_path):
        try:
            inspected_stat_record = inspected_storage_path.lstat()
        except FileNotFoundError:
            return None
        ensure_non_link_entry(inspected_stat_record)
    return inspected_stat_record


def resolve_checked_path(input_storage_path: str | Path) -> Path:
    """Reject path values that cannot be used safely on the local filesystem.

    Args:
        input_storage_path: Candidate local path to validate as volume-rooted and free of links along existing components.
    """
    local_storage_path = validate_storage_path(input_storage_path)
    ensure_no_links(local_storage_path)
    return local_storage_path


def parse_storage_key(storage_relative_key: str, *, non_string_message: str = "Expected a root-relative key") -> tuple[str, ...]:
    """Split a slash-separated key into validated single names without reading disk.

    Args:
        storage_relative_key: Key relative to the caller's storage root.
        non_string_message: Boundary-specific diagnostic for a value other than text.
    """
    if not isinstance(storage_relative_key, str):
        raise ValueError(non_string_message)
    return tuple(validate_storage_filename(relative_key_component) for relative_key_component in storage_relative_key.split("/"))


def inspect_storage_key(storage_root_dir: Path, storage_relative_key: str) -> tuple[Path, os.stat_result | None]:
    """Resolve a key and return its leaf metadata from the same link check.

    Args:
        storage_root_dir: Local storage root joined only after path validation.
        storage_relative_key: Slash-separated key whose components must each be valid single names.

    Returns:
        Checked path and its current metadata, or None for an absent entry.
    """
    relative_key_components = parse_storage_key(storage_relative_key, non_string_message="Expected a relative path")
    # Each part is a single name, so no part can redirect or traverse the root.
    resolved_storage_path = validate_storage_path(storage_root_dir).joinpath(*relative_key_components)
    return resolved_storage_path, ensure_no_links(resolved_storage_path)


def join_storage_key(storage_root_dir: Path, storage_relative_key: str) -> Path:
    """Join a slash-separated application key without accepting native drive syntax.

    Args:
        storage_root_dir: Local storage root joined only after path validation.
        storage_relative_key: Slash-separated key whose components must each be valid single names.
    """
    resolved_storage_path, _ = inspect_storage_key(storage_root_dir, storage_relative_key)
    return resolved_storage_path
