"""Manage portable cache labels and directory trees owned by one cache root."""

import re
from pathlib import Path
from urllib.parse import unquote

from ...core.filesystem.operations import remove_directory_tree_without_links, rename_without_replacement
from ...core.filesystem.paths import resolve_checked_path, validate_storage_filename

_NODE_DIRECTORY_PATTERN = re.compile(r"(.+) #([0-9]+(?:\.[0-9]+)*)")


def encode_cache_label(logical_cache_name: str) -> str:
    """Encode a canvas or node name as one portable cache directory label.

    Args:
        logical_cache_name: Unescaped canvas or node name received from the canvas graph.

    Returns:
        A filesystem-safe label that keeps literal percent escapes distinct.
    """
    encoded_cache_label = re.sub(
        r'[<>:"/\\|?*%\x00-\x1f]|[ .]+$',
        lambda unsafe_filename_character: "".join(
            f"%{ord(escaped_filename_character):02X}" for escaped_filename_character in unsafe_filename_character[0]
        ),
        logical_cache_name,
    )
    try:
        return validate_storage_filename(encoded_cache_label)
    except ValueError:
        # Windows device names such as CON and AUX.txt.
        return f"%{ord(encoded_cache_label[0]):02X}" + encoded_cache_label[1:]


def _resolve_owned_cache_paths(
    cache_root_directory: Path,
    cache_entry_path: Path,
    *,
    minimum_relative_depth: int = 0,
) -> tuple[Path, Path]:
    """Resolve one cache root and entry while rejecting links and path escape.

    Args:
        cache_root_directory: Cache root that owns the entry path.
        cache_entry_path: Candidate entry expected below the owning cache root.
        minimum_relative_depth: Minimum number of relative path components required below the root.

    Returns:
        Resolved cache root and entry paths.

    Raises:
        ValueError: If the entry is outside the root or either path contains a link.
    """
    resolved_cache_root = resolve_checked_path(cache_root_directory)
    resolved_cache_entry = resolve_checked_path(cache_entry_path)
    if not resolved_cache_entry.is_relative_to(resolved_cache_root):
        raise ValueError("Cache entry is outside its owning cache root")
    relative_cache_parts = resolved_cache_entry.relative_to(resolved_cache_root).parts
    if len(relative_cache_parts) < minimum_relative_depth:
        raise ValueError("Cache entry is outside its owning cache root")
    return resolved_cache_root, resolved_cache_entry


def remove_cache_tree(cache_root_directory: Path, cache_entry_path: Path) -> None:
    """Remove one directory tree only when it belongs to the supplied cache root.

    Args:
        cache_root_directory: Cache root that owns the entry path.
        cache_entry_path: Directory tree to remove without following links.

    Raises:
        ValueError: If the entry is outside the root or the tree contains a link or junction.
        NotADirectoryError: If the existing entry is not a directory.
    """
    _, resolved_cache_entry = _resolve_owned_cache_paths(cache_root_directory, cache_entry_path)
    if not resolved_cache_entry.exists():
        return
    if not resolved_cache_entry.is_dir():
        raise NotADirectoryError("Expected a cache directory")
    remove_directory_tree_without_links(resolved_cache_entry)


def ensure_cache_directory(cache_directory_path: Path, previous_cache_directory: Path | None = None) -> None:
    """Create a cache directory or rename its previous label without replacing data.

    Args:
        cache_directory_path: Cache directory path to create or move into place.
        previous_cache_directory: Existing labeled directory that may be renamed to the target.
    """
    resolved_cache_directory = resolve_checked_path(cache_directory_path)
    if previous_cache_directory is not None:
        resolved_previous_directory = resolve_checked_path(previous_cache_directory)
        if resolved_previous_directory.name != resolved_cache_directory.name and resolved_previous_directory.is_dir():
            rename_without_replacement(resolved_previous_directory, resolved_cache_directory)
            return
    resolved_cache_directory.mkdir(exist_ok=True)


def map_node_directories(canvas_directory_path: Path) -> dict[str, Path]:
    """Map node identifiers to the existing cache directories under one canvas.

    Args:
        canvas_directory_path: Canvas cache directory containing labeled node directories.

    Returns:
        Existing node directories keyed by their canvas node identifier.

    Raises:
        ValueError: If two directory labels claim the same node identifier.
    """
    resolved_canvas_directory = resolve_checked_path(canvas_directory_path)
    node_directories_by_identifier: dict[str, Path] = {}
    for directory_entry_path in resolved_canvas_directory.iterdir():
        directory_name_match = _NODE_DIRECTORY_PATTERN.fullmatch(directory_entry_path.name)
        if directory_name_match and directory_entry_path.is_dir():
            node_directory_identifier = directory_name_match[2]
            if node_directory_identifier in node_directories_by_identifier:
                raise ValueError("Ambiguous cache node identifier")
            node_directories_by_identifier[node_directory_identifier] = directory_entry_path
    return node_directories_by_identifier


def inspect_cache_inventory(cache_root_path: Path) -> dict[str, dict[str, str]]:
    """Index existing node names by canvas name below one cache root.

    Args:
        cache_root_path: Cache directory containing labeled canvas directories.

    Returns:
        Canvas labels mapped to node identifiers and decoded node names.
    """
    resolved_cache_root = resolve_checked_path(cache_root_path)
    inventory_by_canvas_name: dict[str, dict[str, str]] = {}
    for canvas_directory_path in sorted(resolved_cache_root.iterdir()):
        if canvas_directory_path.is_dir():
            node_directories_by_identifier = map_node_directories(resolve_checked_path(canvas_directory_path))
            canvas_cache_label = unquote(canvas_directory_path.name)
            inventory_by_canvas_name[canvas_cache_label] = {
                node_directory_identifier: unquote(node_directory_path.name.rsplit(" #", 1)[0])
                for node_directory_identifier, node_directory_path in sorted(node_directories_by_identifier.items())
            }
    return inventory_by_canvas_name
