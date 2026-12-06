"""Data paths and atomic file primitives shared by every layer."""

import ctypes
import os
import stat
import sys
import time
from collections.abc import Mapping
from pathlib import Path, PureWindowsPath

from .errors import ConfigurationError, StorageError


def data_home(environ: Mapping[str, str] | None = None) -> Path:
    values = os.environ if environ is None else environ
    override = values.get("ASTROPHOTO_HOME")
    if override is None:
        return Path.home() / ".astrophoto"
    if not override.strip() or "\0" in override:
        raise ConfigurationError("ASTROPHOTO_HOME must be a nonempty absolute directory path")
    path = Path(override)
    if not path.is_absolute():
        raise ConfigurationError("ASTROPHOTO_HOME must be an absolute directory path")
    return path  # No exists(), mkdir(), scans or database creation.


def retry_windows_file_operation(operation, *, winerrors=(5, 32, 33)):
    """Give transient Windows access or sharing conflicts time to clear."""
    for delay in (0.05, 0.1, 0.2, 0.4):
        try:
            return operation()
        except PermissionError as exc:
            if getattr(exc, "winerror", None) not in winerrors:
                raise
            time.sleep(delay)
    return operation()


def rename_noreplace(source, destination):
    """Atomically publish without overwriting an existing destination."""
    if os.name == "nt":
        os.rename(source, destination)
        return
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        result = libc.renameat2(-100, os.fsencode(source), -100, os.fsencode(destination), 1)
    elif sys.platform == "darwin":
        result = libc.renamex_np(os.fsencode(source), os.fsencode(destination), 4)
    else:
        raise StorageError("ATOMIC_PUBLISH_UNAVAILABLE")
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


def checked_path(value: str | Path) -> Path:
    if not isinstance(value, (str, Path)):
        raise StorageError("INVALID_STORAGE_PATH")
    raw = str(value)
    path = Path(raw)
    if (not path.is_absolute() or "\0" in raw or raw.startswith(("//", "\\\\"))
            or ".." in path.parts or path == path.parent):
        raise StorageError("INVALID_STORAGE_PATH")
    for part in path.parts[1:]:
        if (any(char in '<>:"|?*' for char in part) or PureWindowsPath(part).is_reserved() or part.endswith((" ", "."))
                or any(ord(char) < 32 for char in part)):
            raise StorageError("INVALID_STORAGE_PATH")
    for component in [*reversed(path.parents), path]:
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise StorageError("INVALID_STORAGE_PATH", "Links and reparse points are unsupported")
    if os.name == "nt":
        import ctypes

        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) == 4:
            raise StorageError("INVALID_STORAGE_PATH", "Network volumes are unsupported")
    return path
