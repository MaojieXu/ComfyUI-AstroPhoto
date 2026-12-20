"""Local path validation shared by registration, file I/O and recovery."""

import os
import re
import sys
from pathlib import Path
from string import ascii_uppercase

from ..core.errors import StorageError
from ..core.paths import checked_path, rename_noreplace, retry_windows_file_operation

__all__ = [
    "canonicalize_root", "checked_path", "ensure_local_volume", "list_local_directory", "overlaps",
    "rename_noreplace", "retry_windows_file_operation", "safe_join_workspace", "system_roots",
    "validate_no_overlap", "volume_identity",
]


def ensure_local_volume(path: Path) -> None:
    if not sys.platform.startswith("linux"):
        return
    # Bind mounts are represented by their underlying filesystem type.
    # mountinfo escapes whitespace in mount points.
    mount_table = Path("/proc/self/mountinfo")
    if not mount_table.is_file():
        return
    network = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "9p", "afs", "ceph", "glusterfs", "davfs2"}
    best_parts = 0
    filesystem = ""
    for entry in mount_table.read_text(encoding="utf-8", errors="surrogateescape").splitlines():
        prefix, _, details = entry.partition(" - ")
        mount = Path(re.sub(r"\\([0-7]{3})", lambda part: chr(int(part[1], 8)), prefix.split()[4]))
        if len(mount.parts) >= best_parts and path.is_relative_to(mount):
            best_parts = len(mount.parts)
            filesystem = details.split()[0]
    if filesystem in network or filesystem.startswith("fuse."):
        raise StorageError("INVALID_STORAGE_PATH", "Network or user-space filesystem is unsupported")


def system_roots() -> list[Path]:
    if os.name == "nt":
        return [Path(value).resolve() for key in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)")
                if (value := os.environ.get(key))]
    return [Path(p) for p in ("/etc", "/usr", "/bin", "/sbin", "/proc", "/sys", "/dev")]


def canonicalize_root(value: str | Path) -> Path:
    path = checked_path(checked_path(value).resolve())
    if Path.home().resolve().is_relative_to(path) or any(path.is_relative_to(root) for root in system_roots()):
        raise StorageError("INVALID_STORAGE_PATH")
    if path.exists() and not path.is_dir():
        raise StorageError("INVALID_STORAGE_PATH")
    ensure_local_volume(path)
    return path


def overlaps(left: Path, right: Path) -> bool:
    return left.is_relative_to(right) or right.is_relative_to(left)


def volume_identity(path: Path) -> str:
    """Identify the mounted filesystem independently of its path or drive letter."""
    if os.name != "nt":
        return f"device:{path.stat().st_dev}"

    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    root = ctypes.create_unicode_buffer(32768)
    volume = ctypes.create_unicode_buffer(128)
    mount_path = kernel.GetVolumePathNameW
    mount_path.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
    mount_name = kernel.GetVolumeNameForVolumeMountPointW
    mount_name.argtypes = mount_path.argtypes
    if not mount_path(str(path), root, len(root)) or not mount_name(root.value, volume, len(volume)):
        raise ctypes.WinError(ctypes.get_last_error())
    return volume.value.casefold()


def validate_no_overlap(candidate: Path, reserved: list[Path], data_root: Path, allowed: Path | None) -> None:
    if (any(overlaps(candidate, path) for path in reserved)
            or overlaps(candidate, data_root) and candidate != allowed):
        raise StorageError("STORAGE_PATH_CONFLICT")


def safe_join_workspace(root: Path, key: str) -> Path:
    if not key or "\\" in key or any(p in {"", ".", ".."} for p in key.split("/")):
        raise StorageError("INVALID_RELATIVE_KEY")
    candidate = checked_path(root.joinpath(*key.split("/")))
    if not candidate.is_relative_to(root):
        raise StorageError("INVALID_RELATIVE_KEY")
    return candidate


def create_local_directory(parent: str, name: str) -> Path:
    """Create one new local directory without replacing an existing entry."""
    if not name or name in {".", ".."} or "/" in name or "\\" in name:
        raise StorageError("INVALID_STORAGE_PATH")
    selected_parent = Path(parent)
    if not selected_parent.is_absolute() or not selected_parent.is_dir():
        raise StorageError("INVALID_STORAGE_PATH")
    target = canonicalize_root(selected_parent / name)
    try:
        target.mkdir()
    except FileExistsError as exc:
        raise StorageError("TARGET_NOT_EMPTY", "A file or folder with this name already exists") from exc
    return target


def list_local_directory(raw: str | None, *, include_files: bool = False) -> dict:
    """List direct entries in a validated local directory or enumerate its roots."""
    if raw is None:
        if os.name == "nt":
            import ctypes
            roots = [str(Path(f"{letter}:/")) for letter in ascii_uppercase
                     if ctypes.windll.kernel32.GetDriveTypeW(f"{letter}:\\") in (2, 3, 6)]
        else:
            roots = [str(Path.home())]
        return {"path": None, "parent": None, "directories": [{"name": root, "path": root} for root in roots]}
    path = Path(raw)
    if path != Path(path.anchor) or not path.is_absolute():
        path = checked_path(path)
    elif os.name == "nt":
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path)) == 4:
            raise StorageError("INVALID_STORAGE_PATH")
    ensure_local_volume(path)
    if not path.is_dir():
        raise StorageError("INVALID_STORAGE_PATH")
    directories = []
    files = []
    with os.scandir(path) as entries:
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False) and not entry.is_symlink():
                    checked_path(Path(entry.path))
                    directories.append({"name": entry.name, "path": entry.path})
                elif include_files and entry.is_file(follow_symlinks=False):
                    checked_path(Path(entry.path))
                    files.append({"name": entry.name, "path": entry.path})
            except StorageError as exc:
                if exc.code != "INVALID_STORAGE_PATH":
                    raise
                continue
            except OSError:
                continue
    directories.sort(key=lambda item: item["name"].casefold())
    files.sort(key=lambda item: item["name"].casefold())
    return {"path": str(path), "parent": str(path.parent) if path.parent != path else None,
            "directories": directories, "files": files}
