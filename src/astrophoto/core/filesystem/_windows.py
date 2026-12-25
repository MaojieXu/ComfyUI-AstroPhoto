"""Windows path, volume and file-handle capabilities.

Windows-only modules are imported inside the operations that need them so Core
imports do not depend on native Windows extensions.
"""

import ctypes
import os
import re
import stat
import sys
from pathlib import Path

_WINDOWS_DRIVE_PATTERN = re.compile(r"[A-Za-z]:")
# GetDriveTypeW identifies removable, fixed and RAM disks respectively.
_LOCAL_WINDOWS_DRIVE_TYPES = (2, 3, 6)
_RETRYABLE_WINDOWS_ERROR_CODES = (32, 33)  # Sharing violation and lock violation.
_FIRST_PRINTABLE_CODE_POINT = 0x20


def is_windows_platform() -> bool:
    """Return whether native Windows filesystem semantics are available."""
    return os.name == "nt"


def is_local_storage_volume(local_storage_path: Path) -> bool:
    """Accept removable, fixed and RAM drives according to Windows drive type.

    Args:
        local_storage_path: Absolute local path whose drive anchor is classified.

    Raises:
        NotImplementedError: If native Windows volume classification is unavailable.
    """
    if not is_windows_platform():
        raise NotImplementedError("Storage volume classification requires Windows")
    return ctypes.windll.kernel32.GetDriveTypeW(local_storage_path.anchor) in _LOCAL_WINDOWS_DRIVE_TYPES


def _is_reserved_name(storage_file_name: str) -> bool:
    """Check Windows device names using the interpreter's reserved-name rules.

    Args:
        storage_file_name: Filename component tested against Windows reserved-name rules.
    """
    if sys.version_info >= (3, 13):
        from ntpath import isreserved

        return isreserved(storage_file_name)
    from pathlib import PureWindowsPath

    return PureWindowsPath(storage_file_name).is_reserved()


def validate_storage_filename(storage_file_name: str) -> str:
    """Reject empty, reserved or invalid Windows filename components before joining.

    Args:
        storage_file_name: Single filename component to validate for Windows storage paths.
    """
    if (
        not isinstance(storage_file_name, str)
        or not storage_file_name
        or storage_file_name.endswith((" ", "."))
        or any(
            file_name_character in '<>:"/\\|?*' or ord(file_name_character) < _FIRST_PRINTABLE_CODE_POINT
            for file_name_character in storage_file_name
        )
        or _is_reserved_name(storage_file_name)
    ):
        raise ValueError("Invalid filename")
    return storage_file_name


def validate_storage_path(input_storage_path: str | Path) -> Path:
    """Require an absolute path below a drive root without probing mapped drives.

    Args:
        input_storage_path: Absolute local path to validate component by component.
    """
    if not isinstance(input_storage_path, (str, Path)):
        raise ValueError("Expected a local path")
    local_storage_path = Path(input_storage_path)
    if (
        not _WINDOWS_DRIVE_PATTERN.fullmatch(local_storage_path.drive)
        or not local_storage_path.is_absolute()
        or local_storage_path == local_storage_path.parent
    ):
        raise ValueError("Expected an absolute local path below a volume root")
    for storage_path_component in local_storage_path.parts[1:]:
        validate_storage_filename(storage_path_component)
    return local_storage_path


def is_reparse_point(file_stat_record: os.stat_result) -> bool:
    """Return whether file metadata carries the Windows reparse point attribute."""
    return is_windows_platform() and bool(getattr(file_stat_record, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def is_transient_sharing_error(file_sharing_error: OSError) -> bool:
    """Return whether Windows reports a retryable sharing or lock violation."""
    return is_windows_platform() and getattr(file_sharing_error, "winerror", None) in _RETRYABLE_WINDOWS_ERROR_CODES


def rename_without_replacement(source_publish_path: Path, destination_publish_path: Path) -> None:
    """Publish a file or directory without replacing an existing destination.

    Args:
        source_publish_path: Existing path to publish.
        destination_publish_path: Absent target path.

    Raises:
        NotImplementedError: If native Windows rename semantics are unavailable.
        FileExistsError: If the destination already exists.
    """
    if not is_windows_platform():
        raise NotImplementedError("Non-replacing rename requires Windows")
    os.rename(source_publish_path, destination_publish_path)


def probe_exclusive_file(local_storage_path: Path) -> None:
    """Raise when another handle owns an existing file, then close the probe handle.

    Args:
        local_storage_path: Existing file to probe without sharing access.

    Raises:
        NotImplementedError: If Windows exclusive handle semantics are unavailable.
        OSError: If the file is held open or cannot be inspected.
    """
    if not is_windows_platform():
        raise NotImplementedError("Exclusive file probe requires Windows")
    import _winapi

    probe_file_handle = _winapi.CreateFile(
        str(local_storage_path),
        _winapi.GENERIC_READ,
        0,
        0,
        _winapi.OPEN_EXISTING,
        0,
        0,
    )
    _winapi.CloseHandle(probe_file_handle)
