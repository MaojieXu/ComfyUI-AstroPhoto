"""Locate, validate, and run the local Siril command-line executable."""

from __future__ import annotations

import ctypes
import math
import os
import re
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from numbers import Real
from pathlib import Path
from typing import Any, Literal

from astropy.io import fits

from . import session
from .workspace import remove_workspace

ProgramStatus = Literal["ready", "not_found", "invalid", "unsupported"]

_EXECUTABLE_NAME = "siril-cli.exe"
_WINDOWS_DRIVE = re.compile(r"[A-Za-z]:")
_VERSION_LINE = re.compile(r"(?im)^[ \t]*siril[ \t]+v?(\d+)\.(\d+)\.(\d+)[^\r\n]*\r?$")
_OPERATION_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
_OPERATION_TOKEN = re.compile(r"[^\s\"\x00-\x1f]+\Z")
_CREATION_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

VERSION_TIMEOUT_SECONDS = 5.0
PROCESS_TIMEOUT_SECONDS = 120.0


def _is_local_absolute(path: Path) -> bool:
    """Require an absolute path on a local drive."""
    if not isinstance(path, Path) or not path.is_absolute():
        return False
    if os.name == "nt":
        return _WINDOWS_DRIVE.fullmatch(path.drive) is not None
    return not path.as_posix().startswith("//")


def _trusted_executable(path: Path) -> tuple[ProgramStatus, Path | None]:
    """Check executable identity and reject links before inspecting program metadata."""
    if not _is_local_absolute(path) or path.name.casefold() != _EXECUTABLE_NAME:
        return "invalid", None
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "not_found", None
    except OSError:
        return "invalid", None
    reparse = bool(getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))
    if stat.S_ISLNK(info.st_mode) or reparse or not stat.S_ISREG(info.st_mode):
        return "invalid", None
    try:
        resolved = path.resolve(strict=True)
    except FileNotFoundError:
        return "not_found", None
    except (OSError, RuntimeError):
        return "invalid", None
    if not _is_local_absolute(resolved) or resolved.name.casefold() != _EXECUTABLE_NAME:
        return "invalid", None
    return "ready", resolved


def _query_version_string(version: Any, block: ctypes.c_void_p, path: str) -> str:
    """Read a version resource string from the Windows executable metadata."""
    pointer = ctypes.c_void_p()
    length = ctypes.c_uint32()
    query = version.VerQueryValueW
    if not query(block, path, ctypes.byref(pointer), ctypes.byref(length)) or not pointer.value or not length.value:
        return ""
    return ctypes.wstring_at(pointer.value, length.value).split("\0", 1)[0]


def _windows_product_name(path: Path) -> str | None:
    """Read the Windows product name without launching the executable."""
    if os.name != "nt":
        return None
    try:
        version = ctypes.WinDLL("version", use_last_error=True)
        version.GetFileVersionInfoSizeW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32)]
        version.GetFileVersionInfoSizeW.restype = ctypes.c_uint32
        version.GetFileVersionInfoW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        version.GetFileVersionInfoW.restype = ctypes.c_int
        version.VerQueryValueW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        version.VerQueryValueW.restype = ctypes.c_int
        handle = ctypes.c_uint32()
        size = int(version.GetFileVersionInfoSizeW(str(path), ctypes.byref(handle)))
        if size <= 0:
            return None
        buffer = ctypes.create_string_buffer(size)
        block = ctypes.cast(buffer, ctypes.c_void_p)
        if not version.GetFileVersionInfoW(str(path), 0, size, block):
            return None
        translation_pointer = ctypes.c_void_p()
        translation_length = ctypes.c_uint32()
        if (
            not version.VerQueryValueW(
                block,
                r"\VarFileInfo\Translation",
                ctypes.byref(translation_pointer),
                ctypes.byref(translation_length),
            )
            or not translation_pointer.value
        ):
            return None
        count = translation_length.value // 4
        pairs = ctypes.cast(translation_pointer, ctypes.POINTER(ctypes.c_uint16))
        for index in range(count):
            language = int(pairs[index * 2])
            codepage = int(pairs[index * 2 + 1])
            prefix = rf"\StringFileInfo\{language:04x}{codepage:04x}"
            product_name = _query_version_string(version, block, rf"{prefix}\ProductName").strip()
            if product_name:
                return product_name
    except (AttributeError, OSError):
        return None
    return None


def _is_siril_product_name(value: str) -> bool:
    """Match product metadata against accepted Siril names."""
    return re.match(r"siril\b", value.strip(), re.IGNORECASE) is not None


def validate(path: Path) -> tuple[ProgramStatus, str | None]:
    """Validate one local Siril CLI path and report its CLI version."""
    status, executable = _trusted_executable(path)
    if status != "ready" or executable is None:
        return status, None
    product_name = _windows_product_name(executable)
    if product_name is not None and not _is_siril_product_name(product_name):
        return "invalid", None
    with tempfile.TemporaryDirectory(prefix="astrophoto-siril-version-") as temporary:
        workdir = Path(temporary)
        try:
            completed = subprocess.run(
                [str(executable), "--version"],
                cwd=workdir,
                env=session.isolated_environment(workdir),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=VERSION_TIMEOUT_SECONDS,
                check=False,
                shell=False,
                creationflags=_CREATION_FLAGS,
            )
        except (OSError, subprocess.TimeoutExpired):
            return "invalid", None
    if completed.returncode != 0:
        return "invalid", None
    match = _VERSION_LINE.search(f"{completed.stdout}\n{completed.stderr}")
    if match is None:
        return "invalid", None
    major, minor, patch = (int(part) for part in match.groups())
    version = f"{major}.{minor}.{patch}"
    if (major, minor, patch) < (1, 4, 5):
        return "unsupported", version
    return "ready", version


def _detection_candidates() -> Iterator[Path]:
    """Yield candidate installation paths for local validation."""
    for raw in os.environ.get("PATH", "").split(os.pathsep):
        entry = raw.strip().strip('"')
        if not entry:
            continue
        directory = Path(entry)
        if directory.is_absolute():
            yield directory / _EXECUTABLE_NAME
    if os.name != "nt":
        return
    roots = (
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("ProgramW6432"),
    )
    for root in roots:
        if root:
            yield Path(root) / "Siril" / "bin" / _EXECUTABLE_NAME
    local = os.environ.get("LOCALAPPDATA")
    if local:
        yield Path(local) / "Programs" / "Siril" / "bin" / _EXECUTABLE_NAME


def detect() -> Path | None:
    """Return the first trusted local CLI candidate on PATH or in standard Windows directories."""
    seen: set[str] = set()
    for candidate in _detection_candidates():
        key = os.path.normcase(os.path.abspath(candidate))
        if key in seen:
            continue
        seen.add(key)
        status, executable = _trusted_executable(candidate)
        if status != "ready" or executable is None:
            continue
        if os.name == "nt":
            product_name = _windows_product_name(executable)
            if product_name is None or not _is_siril_product_name(product_name):
                continue
        return candidate
    return None


def _finite_float(name: str, value: object) -> float:
    """Reject non-finite values before command serialization."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a finite number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _local_input(path: Path) -> Path:
    """Resolve and validate the working input before starting Siril."""
    if not _is_local_absolute(path):
        raise ValueError("Source must be a local absolute path")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise FileNotFoundError("Source image not found") from exc
    if not resolved.is_file():
        raise ValueError("Source must be a regular file")
    return resolved


def _local_target(path: Path, source: Path) -> Path:
    """Check the destination and prevent overwriting the source."""
    if not _is_local_absolute(path) or path.name in ("", ".", ".."):
        raise ValueError("Target must be a local absolute file path")
    try:
        parent = path.parent.resolve(strict=True)
    except OSError as exc:
        raise FileNotFoundError("Target directory not found") from exc
    if not parent.is_dir():
        raise ValueError("Target parent must be a directory")
    target = parent / path.name
    if target == source:
        raise ValueError("Target must differ from source")
    if target.exists() or target.is_symlink():
        raise FileExistsError("Target already exists")
    return target


def _stat_identity(path: Path) -> tuple[int, int, int, int]:
    """Capture file metadata for comparison before publication."""
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _script_path(path: Path) -> str:
    """Encode a local path for a Siril script command."""
    value = path.as_posix()
    if any(character in value for character in '\x00\r\n"'):
        raise ValueError("Unsupported character in Siril path")
    return value


def _operation_command(operation: tuple[str, ...]) -> str:
    """Serialize a validated operation as one Siril command."""
    if not operation or not _OPERATION_NAME.fullmatch(operation[0]):
        raise ValueError("Invalid Siril operation")
    if any(not isinstance(token, str) or not _OPERATION_TOKEN.fullmatch(token) for token in operation[1:]):
        raise ValueError("Invalid Siril operation argument")
    return " ".join(operation)


def _commands(source: Path, result: Path, operation: tuple[str, ...]) -> tuple[str, str, str, str]:
    """Assemble a bounded sequence of commands for a single image."""
    return (
        f'load "{_script_path(source)}"',
        _operation_command(operation),
        f'save "{_script_path(result)}"',
        "close",
    )


def _siril_output(workdir: Path) -> Path:
    """Locate the expected Siril output inside its workspace."""
    outputs = [candidate for extension in (".fit", ".fits", ".fts") if (candidate := workdir / f"result{extension}").is_file()]
    if len(outputs) != 1:
        raise RuntimeError("Siril did not create result.fit")
    return outputs[0]


def _validate_output(path: Path) -> None:
    """Check that the generated FITS file can be accepted as an image result."""
    if not path.is_file():
        raise RuntimeError("Siril did not create an output file")
    try:
        with fits.open(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
            if not hdus:
                raise ValueError("FITS file has no HDU")
            header = hdus[0].header
            data = hdus[0].data
            if data is None:
                raise ValueError("FITS file has no image data")
            shape = tuple(data.shape)
            dtype = data.dtype
            bitpix = header.get("BITPIX")
            del data
    except Exception as exc:
        raise RuntimeError("Siril produced invalid FITS output") from exc
    if len(shape) not in (2, 3) or not shape or min(shape) <= 0:
        raise RuntimeError("Siril output must be a non-empty image")
    if bitpix != -32 or dtype.kind != "f" or dtype.itemsize != 4:
        raise RuntimeError("Siril output must be 32-bit float FITS")


def select_primary_image_hdu(fits_hdu_sequence: Any) -> Any:
    """Select the first supported non-empty FITS image HDU.

    Args:
        fits_hdu_sequence: Opened FITS HDU sequence to inspect.

    Returns:
        First mono or RGB image HDU.
    """
    for opened_image_hdu in fits_hdu_sequence:
        if isinstance(opened_image_hdu, (fits.PrimaryHDU, fits.ImageHDU, fits.CompImageHDU)):
            opened_image_shape = opened_image_hdu.shape
            if (len(opened_image_shape) == 2 or len(opened_image_shape) == 3 and opened_image_shape[0] == 3) and min(
                opened_image_shape
            ) > 0:
                return opened_image_hdu
    raise ValueError("Expected a mono or RGB FITS image HDU")


def _publish_no_overwrite(result: Path, target: Path) -> None:
    """Publish a completed result without replacing an existing file."""
    if target.exists() or target.is_symlink():
        raise FileExistsError("Target already exists")
    try:
        os.link(result, target)
        return
    except FileExistsError as exc:
        raise FileExistsError("Target already exists") from exc
    except OSError:
        pass
    if target.exists() or target.is_symlink():
        raise FileExistsError("Target already exists")
    try:
        destination = target.open("xb")
    except FileExistsError as exc:
        raise FileExistsError("Target already exists") from exc
    opened = os.fstat(destination.fileno())
    try:
        with destination, result.open("rb") as origin:
            shutil.copyfileobj(origin, destination, 1024 * 1024)
            destination.flush()
            os.fsync(destination.fileno())
    except BaseException as original:
        try:
            current = target.lstat()
            if stat.S_ISREG(current.st_mode) and (current.st_dev, current.st_ino) == (opened.st_dev, opened.st_ino):
                target.unlink()
        except OSError as cleanup:
            original.add_note(f"Target cleanup failed: {type(cleanup).__name__}")
        raise


class SirilDriver:
    """Run fixed Siril operations using one previously validated local executable."""

    def __init__(self, path: Path) -> None:
        """Bind subsequent operations to the selected executable."""
        self.path = path

    def inspect_image_shape(self, source_filesystem_path: Path) -> tuple[int, ...]:
        """Read one working FITS image shape without scaling stored samples.

        Args:
            source_filesystem_path: Local working image file to inspect.

        Returns:
            Shape of the first supported FITS image HDU.
        """
        with fits.open(
            source_filesystem_path,
            mode="readonly",
            memmap=True,
            do_not_scale_image_data=True,
        ) as opened_fits_hdus:
            return tuple(select_primary_image_hdu(opened_fits_hdus).shape)

    def run_image(
        self,
        source: Path,
        target: Path,
        *,
        operation: tuple[str, ...],
        cancel: Callable[[], None],
    ) -> None:
        """Run one fixed operation on a single image in an isolated task directory."""
        if not callable(cancel):
            raise TypeError("cancel must be callable")
        _operation_command(operation)
        source = _local_input(source)
        target = _local_target(target, source)
        source_identity = _stat_identity(source)
        cancel()

        workdir = Path(tempfile.mkdtemp(prefix="astrophoto-siril-")).resolve()
        try:
            commands = _commands(source, workdir / "result", operation)
            session.run(
                self.path,
                commands,
                cancel=cancel,
                timeout=PROCESS_TIMEOUT_SECONDS,
            )
            cancel()
            if _stat_identity(source) != source_identity:
                raise RuntimeError("Source image changed during Siril processing")
            result = _siril_output(workdir)
            _validate_output(result)
            _publish_no_overwrite(result, target)
        finally:
            remove_workspace(workdir)

    def autostretch(
        self,
        source: Path,
        target: Path,
        *,
        shadowsclip: float,
        targetbg: float,
        linked: bool,
        cancel: Callable[[], None],
    ) -> None:
        """Run the Siril stretch command on a working image."""
        shadowsclip = _finite_float("shadowsclip", shadowsclip)
        targetbg = _finite_float("targetbg", targetbg)
        if not 0.0 <= targetbg <= 1.0:
            raise ValueError("targetbg must be between 0 and 1")
        if type(linked) is not bool:
            raise TypeError("linked must be a boolean")
        operation: tuple[str, ...] = ("autostretch",)
        if linked:
            operation += ("-linked",)
        operation += (repr(shadowsclip), repr(targetbg))
        self.run_image(source, target, operation=operation, cancel=cancel)
