"""Validate Windows drive paths. Storage owns volume eligibility checks."""

import stat
import sys
from pathlib import Path

if sys.version_info >= (3, 13):
    from ntpath import isreserved as _is_reserved_name
else:
    from pathlib import PureWindowsPath

    def _is_reserved_name(name: str) -> bool:
        return PureWindowsPath(name).is_reserved()


def validate_filename(name: str) -> str:
    """Validate one Windows filename before joining it to a directory."""
    if (
        not isinstance(name, str)
        or not name
        or name.endswith((" ", "."))
        or any(char in '<>:"/\\|?*' or ord(char) < 32 for char in name)
        or _is_reserved_name(name)
    ):
        raise ValueError("Invalid filename")
    return name


def validate_path(value: str | Path) -> Path:
    """Reject device namespaces, UNC paths and roots without probing mapped drives."""
    if not isinstance(value, (str, Path)):
        raise ValueError("Expected a local path")
    raw = str(value)
    path = Path(value)
    if not path.is_absolute() or path == path.parent or raw.startswith(("//", "\\\\")) or path.drive.startswith("\\\\"):
        raise ValueError("Expected an absolute local path below a volume root")
    for part in path.parts[1:]:
        validate_filename(part)
    return path


def ensure_no_links(path: Path) -> None:
    """Inspect existing ancestors and the leaf. This check does not lock the path."""
    for component in (*reversed(path.parents), path):
        try:
            info = component.lstat()
        except FileNotFoundError:
            return
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("Links and reparse points are unsupported")


def checked_path(value: str | Path) -> Path:
    path = validate_path(value)
    ensure_no_links(path)
    return path


def safe_join(root: Path, relative: str) -> Path:
    """Join a slash-separated application key without accepting native drive syntax."""
    if not isinstance(relative, str):
        raise ValueError("Expected a relative path")
    parts = relative.split("/")
    for part in parts:
        validate_filename(part)
    # Each part is a single name, so no part can redirect or traverse the root.
    target = validate_path(root).joinpath(*parts)
    ensure_no_links(target)
    return target
