"""Locate, validate, and run the local Siril command-line executable."""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal

import numpy
from astropy.io import fits

from . import session
from .arguments import ensure_boolean_value, validate_finite_number
from .image_bridge import siril_image_exchange_adapter
from .workspace import remove_workspace_directory

type SirilProgramStatus = Literal["ready", "not_found", "invalid", "unsupported"]

SIRIL_EXECUTABLE_FILENAME = "siril-cli.exe"
WINDOWS_DRIVE_PATTERN = re.compile(r"[A-Za-z]:")
SIRIL_VERSION_LINE_PATTERN = re.compile(r"(?im)^[ \t]*siril[ \t]+v?(\d+)\.(\d+)\.(\d+)[^\r\n]*\r?$")
SIRIL_OPERATION_NAME_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
SIRIL_OPERATION_ARGUMENT_PATTERN = re.compile(r"[^\s\"\x00-\x1f]+\Z")

EXECUTABLE_SEARCH_PATH_ENVIRONMENT_KEY = "PATH"
PROGRAM_FILES_ENVIRONMENT_KEY = "ProgramFiles"
PROGRAM_FILES_X86_ENVIRONMENT_KEY = "ProgramFiles(x86)"
PROGRAM_FILES_W6432_ENVIRONMENT_KEY = "ProgramW6432"
LOCAL_APP_DATA_ENVIRONMENT_KEY = "LOCALAPPDATA"

VERSION_PROBE_TIMEOUT_SECONDS = 5.0
IMAGE_OPERATION_TIMEOUT_SECONDS = 120.0
RESULT_COPY_BUFFER_BYTES = 1024 * 1024
MINIMUM_SUPPORTED_SIRIL_VERSION = (1, 4, 5)
FITS_FLOAT32_BITPIX = -32
FITS_FLOAT32_DTYPE_KIND = "f"
FITS_FLOAT32_ITEM_SIZE_BYTES = 4


def _is_local_absolute(candidate_filesystem_path: Path) -> bool:
    """Report whether one filesystem path is absolute on a local drive.

    Args:
        candidate_filesystem_path: Filesystem path supplied for executable or source access.

    Returns:
        True when the path is absolute and does not denote a remote or device location.
    """
    if not isinstance(candidate_filesystem_path, Path) or not candidate_filesystem_path.is_absolute():
        return False
    if os.name == "nt":
        return WINDOWS_DRIVE_PATTERN.fullmatch(candidate_filesystem_path.drive) is not None
    return not candidate_filesystem_path.as_posix().startswith("//")


def _is_local_siril_path(candidate_executable_path: Path) -> bool:
    """Check the local path and filename before and after resolution.

    Args:
        candidate_executable_path: Candidate spelling or resolved path of the CLI.

    Returns:
        Whether the local absolute path names the expected executable.
    """
    return _is_local_absolute(candidate_executable_path) and candidate_executable_path.name.casefold() == SIRIL_EXECUTABLE_FILENAME


def _inspect_trusted_executable(
    candidate_executable_path: Path,
) -> tuple[SirilProgramStatus, Path | None]:
    """Check executable identity and reject links before inspecting program metadata.

    Args:
        candidate_executable_path: Filesystem path proposed as the local Siril executable.

    Returns:
        Trust status paired with the resolved executable path when it is ready.
    """
    if not _is_local_siril_path(candidate_executable_path):
        return "invalid", None
    try:
        executable_stat_result = candidate_executable_path.lstat()
    except FileNotFoundError:
        return "not_found", None
    except OSError:
        return "invalid", None
    has_reparse_attribute = bool(
        getattr(executable_stat_result, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )
    if (
        stat.S_ISLNK(executable_stat_result.st_mode)
        or has_reparse_attribute
        or not stat.S_ISREG(executable_stat_result.st_mode)
    ):
        return "invalid", None
    try:
        resolved_executable_path = candidate_executable_path.resolve(strict=True)
    except FileNotFoundError:
        return "not_found", None
    except (OSError, RuntimeError):
        return "invalid", None
    if not _is_local_siril_path(resolved_executable_path):
        return "invalid", None
    return "ready", resolved_executable_path


def _read_version_resource_string(
    windows_version_library: Any,
    version_resource_block: ctypes.c_void_p,
    resource_query_path: str,
) -> str:
    """Read one string value from an executable version resource.

    Args:
        windows_version_library: Loaded Windows version metadata library.
        version_resource_block: Pointer to the loaded version resource block.
        resource_query_path: Version resource path identifying the requested string value.

    Returns:
        The requested resource string, or an empty string when it is unavailable.
    """
    version_value_pointer = ctypes.c_void_p()
    version_string_character_count = ctypes.c_uint32()
    version_value_query = windows_version_library.VerQueryValueW
    if (
        not version_value_query(
            version_resource_block,
            resource_query_path,
            ctypes.byref(version_value_pointer),
            ctypes.byref(version_string_character_count),
        )
        or not version_value_pointer.value
        or not version_string_character_count.value
    ):
        return ""
    return ctypes.wstring_at(version_value_pointer.value, version_string_character_count.value).split("\0", 1)[0]


def _read_windows_product_name(candidate_executable_path: Path) -> str | None:
    """Read an executable's Windows product name without launching it.

    Args:
        candidate_executable_path: Local executable whose version resource is inspected.

    Returns:
        The first non-empty product name from the version translations, or None when absent.
    """
    if os.name != "nt":
        return None
    try:
        windows_version_library = ctypes.WinDLL("version", use_last_error=True)
        windows_version_library.GetFileVersionInfoSizeW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        windows_version_library.GetFileVersionInfoSizeW.restype = ctypes.c_uint32
        windows_version_library.GetFileVersionInfoW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        windows_version_library.GetFileVersionInfoW.restype = ctypes.c_int
        windows_version_library.VerQueryValueW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        windows_version_library.VerQueryValueW.restype = ctypes.c_int
        version_info_handle = ctypes.c_uint32()
        version_info_size_bytes = int(
            windows_version_library.GetFileVersionInfoSizeW(
                str(candidate_executable_path), ctypes.byref(version_info_handle)
            )
        )
        if version_info_size_bytes <= 0:
            return None
        version_info_buffer = ctypes.create_string_buffer(version_info_size_bytes)
        version_resource_block = ctypes.cast(version_info_buffer, ctypes.c_void_p)
        if not windows_version_library.GetFileVersionInfoW(
            str(candidate_executable_path), 0, version_info_size_bytes, version_resource_block
        ):
            return None
        translation_data_pointer = ctypes.c_void_p()
        translation_table_bytes = ctypes.c_uint32()
        if (
            not windows_version_library.VerQueryValueW(
                version_resource_block,
                r"\VarFileInfo\Translation",
                ctypes.byref(translation_data_pointer),
                ctypes.byref(translation_table_bytes),
            )
            or not translation_data_pointer.value
        ):
            return None
        translation_pair_count = translation_table_bytes.value // (2 * ctypes.sizeof(ctypes.c_uint16))
        translation_word_pairs = ctypes.cast(
            translation_data_pointer, ctypes.POINTER(ctypes.c_uint16)
        )
        for translation_pair_index in range(translation_pair_count):
            translation_language_identifier = int(translation_word_pairs[translation_pair_index * 2])
            translation_codepage_identifier = int(translation_word_pairs[translation_pair_index * 2 + 1])
            language_resource_prefix = (
                rf"\StringFileInfo\{translation_language_identifier:04x}{translation_codepage_identifier:04x}"
            )
            product_display_name = _read_version_resource_string(
                windows_version_library,
                version_resource_block,
                rf"{language_resource_prefix}\ProductName",
            ).strip()
            if product_display_name:
                return product_display_name
    except (AttributeError, OSError):
        return None
    return None


def _is_siril_product_name(product_display_name: str) -> bool:
    """Report whether Windows product metadata identifies Siril.

    Args:
        product_display_name: Product name read from an executable version resource.

    Returns:
        True when the metadata starts with Siril as a whole word.
    """
    return re.match(r"siril\b", product_display_name.strip(), re.IGNORECASE) is not None


def validate_siril_executable(
    candidate_executable_path: Path,
) -> tuple[SirilProgramStatus, str | None]:
    """Validate one local Siril CLI path and report its CLI version.

    Args:
        candidate_executable_path: Filesystem path proposed as the local Siril CLI executable.

    Returns:
        Validation status paired with the reported CLI version when execution is supported.
    """
    resolved_executable_status, resolved_executable_path = _inspect_trusted_executable(
        candidate_executable_path
    )
    if resolved_executable_status != "ready" or resolved_executable_path is None:
        return resolved_executable_status, None
    product_display_name = _read_windows_product_name(resolved_executable_path)
    if product_display_name is not None and not _is_siril_product_name(product_display_name):
        return "invalid", None
    with tempfile.TemporaryDirectory(prefix="astrophoto-siril-version-") as version_check_directory:
        version_workspace_path = Path(version_check_directory)
        try:
            version_process_result = subprocess.run(
                [str(resolved_executable_path), "--version"],
                cwd=version_workspace_path,
                env=session.build_isolated_siril_environment(version_workspace_path),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=VERSION_PROBE_TIMEOUT_SECONDS,
                check=False,
                shell=False,
                creationflags=session.WINDOWS_PROCESS_CREATION_FLAGS,
            )
        except (OSError, subprocess.TimeoutExpired):
            return "invalid", None
    if version_process_result.returncode != 0:
        return "invalid", None
    version_pattern_match = SIRIL_VERSION_LINE_PATTERN.search(
        f"{version_process_result.stdout}\n{version_process_result.stderr}"
    )
    if version_pattern_match is None:
        return "invalid", None
    reported_version_numbers = tuple(map(int, version_pattern_match.groups()))
    reported_version_text = ".".join(map(str, reported_version_numbers))
    if reported_version_numbers < MINIMUM_SUPPORTED_SIRIL_VERSION:
        return "unsupported", reported_version_text
    return "ready", reported_version_text


def _generate_detection_candidates() -> Iterator[Path]:
    """Yield candidate installation paths for local validation.

    Yields:
        Candidate executable paths from search-path entries and standard Windows locations.
    """
    for path_environment_entry in os.environ.get(
        EXECUTABLE_SEARCH_PATH_ENVIRONMENT_KEY, ""
    ).split(os.pathsep):
        path_directory_entry = path_environment_entry.strip().strip('"')
        if not path_directory_entry:
            continue
        candidate_install_directory = Path(path_directory_entry)
        if candidate_install_directory.is_absolute():
            yield candidate_install_directory / SIRIL_EXECUTABLE_FILENAME
    if os.name != "nt":
        return
    program_files_roots = (
        os.environ.get(PROGRAM_FILES_ENVIRONMENT_KEY),
        os.environ.get(PROGRAM_FILES_X86_ENVIRONMENT_KEY),
        os.environ.get(PROGRAM_FILES_W6432_ENVIRONMENT_KEY),
    )
    for program_files_root_path in program_files_roots:
        if program_files_root_path:
            yield Path(program_files_root_path) / "Siril" / "bin" / SIRIL_EXECUTABLE_FILENAME
    local_app_data_path = os.environ.get(LOCAL_APP_DATA_ENVIRONMENT_KEY)
    if local_app_data_path:
        yield Path(local_app_data_path) / "Programs" / "Siril" / "bin" / SIRIL_EXECUTABLE_FILENAME


def detect_siril_executable() -> Path | None:
    """Return the first trusted local CLI candidate on PATH or in standard Windows directories."""
    inspected_candidate_keys: set[str] = set()
    for executable_candidate_path in _generate_detection_candidates():
        candidate_lookup_key = os.path.normcase(os.path.abspath(executable_candidate_path))
        if candidate_lookup_key in inspected_candidate_keys:
            continue
        inspected_candidate_keys.add(candidate_lookup_key)
        resolved_executable_status, resolved_executable_path = _inspect_trusted_executable(
            executable_candidate_path
        )
        if resolved_executable_status != "ready" or resolved_executable_path is None:
            continue
        if os.name == "nt":
            product_display_name = _read_windows_product_name(resolved_executable_path)
            if product_display_name is None or not _is_siril_product_name(product_display_name):
                continue
        return executable_candidate_path
    return None


def _resolve_local_input_path(candidate_source_path: Path) -> Path:
    """Resolve and validate the working input before starting Siril.

    Args:
        candidate_source_path: Local absolute path proposed as the input image.

    Returns:
        Resolved path to the regular source image file.

    Raises:
        FileNotFoundError: The source image cannot be resolved.
        ValueError: The source path is not local, absolute, or a regular file.
    """
    if not _is_local_absolute(candidate_source_path):
        raise ValueError("Source must be a local absolute path")
    try:
        resolved_source_path = candidate_source_path.resolve(strict=True)
    except OSError as source_resolution_error:
        raise FileNotFoundError("Source image not found") from source_resolution_error
    if not resolved_source_path.is_file():
        raise ValueError("Source must be a regular file")
    return resolved_source_path


def _resolve_local_destination_path(
    candidate_target_path: Path, resolved_source_path: Path
) -> Path:
    """Check the destination and prevent overwriting the source.

    Args:
        candidate_target_path: Requested filesystem destination for the published result.
        resolved_source_path: Resolved source image path that must remain untouched.

    Returns:
        Resolved destination path in an existing parent directory.

    Raises:
        FileNotFoundError: The destination parent directory does not exist.
        FileExistsError: The destination path already exists or is a symbolic link.
        ValueError: The destination is not local, absolute, or distinct from the source.
    """
    if not _is_local_absolute(candidate_target_path) or candidate_target_path.name in ("", ".", ".."):
        raise ValueError("Target must be a local absolute file path")
    try:
        resolved_parent_directory_path = candidate_target_path.parent.resolve(strict=True)
    except OSError as parent_resolution_error:
        raise FileNotFoundError("Target directory not found") from parent_resolution_error
    if not resolved_parent_directory_path.is_dir():
        raise ValueError("Target parent must be a directory")
    resolved_target_path = resolved_parent_directory_path / candidate_target_path.name
    if resolved_target_path == resolved_source_path:
        raise ValueError("Target must differ from source")
    _ensure_target_available(resolved_target_path)
    return resolved_target_path


def _ensure_target_available(result_target_path: Path) -> None:
    """Reject occupied names, including dangling links, before each publication attempt.

    Args:
        result_target_path: Resolved destination for the generated image.

    Raises:
        FileExistsError: The destination name is already taken.
    """
    if result_target_path.exists() or result_target_path.is_symlink():
        raise FileExistsError("Target already exists")


def _read_file_identity(inspected_filesystem_path: Path) -> tuple[int, int, int, int]:
    """Capture file metadata for comparison before publication.

    Args:
        inspected_filesystem_path: Source image whose metadata is compared across the Siril run.

    Returns:
        Device, inode, byte size, and modification time in nanoseconds.
    """
    file_stat_result = inspected_filesystem_path.stat()
    return (
        file_stat_result.st_dev,
        file_stat_result.st_ino,
        file_stat_result.st_size,
        file_stat_result.st_mtime_ns,
    )


def _encode_script_path(local_filesystem_path: Path) -> str:
    """Encode a local path for a Siril script command.

    Args:
        local_filesystem_path: Local source, workspace, or result path written into a script command.

    Returns:
        Forward-slash path text safe to place inside a quoted Siril command string.

    Raises:
        ValueError: The encoded path contains a control character or double quote.
    """
    encoded_posix_path = local_filesystem_path.as_posix()
    if any(
        candidate_path_character in encoded_posix_path
        for candidate_path_character in '\x00\r\n"'
    ):
        raise ValueError("Unsupported character in Siril path")
    return encoded_posix_path


def _render_operation_command(siril_operation_tokens: tuple[str, ...]) -> str:
    """Serialize a validated operation as one Siril command.

    Args:
        siril_operation_tokens: Operation name followed by its validated positional arguments.

    Returns:
        One space-separated Siril command line.

    Raises:
        ValueError: The operation name or any argument token violates Siril command syntax.
    """
    if not siril_operation_tokens or not SIRIL_OPERATION_NAME_PATTERN.fullmatch(
        siril_operation_tokens[0]
    ):
        raise ValueError("Invalid Siril operation")
    if any(
        not isinstance(operation_argument_token, str)
        or not SIRIL_OPERATION_ARGUMENT_PATTERN.fullmatch(operation_argument_token)
        for operation_argument_token in siril_operation_tokens[1:]
    ):
        raise ValueError("Invalid Siril operation argument")
    return " ".join(siril_operation_tokens)


def _build_image_command_sequence(
    source_filesystem_path: Path,
    result_base_filesystem_path: Path,
    validated_operation_command: str,
) -> tuple[str, str, str, str]:
    """Assemble a bounded sequence of commands for a single image.

    Args:
        source_filesystem_path: Local image path loaded by the Siril session.
        result_base_filesystem_path: Workspace result base path where Siril writes the output image.
        validated_operation_command: Immutable command rendered from the validated tokens.

    Returns:
        Load, operation, save, and close commands in execution order.
    """
    return (
        f'load "{_encode_script_path(source_filesystem_path)}"',
        validated_operation_command,
        f'save "{_encode_script_path(result_base_filesystem_path)}"',
        "close",
    )


def _locate_siril_output_path(workspace_directory_path: Path) -> Path:
    """Locate the expected Siril output inside its workspace.

    Args:
        workspace_directory_path: Isolated task directory containing Siril-generated files.

    Returns:
        The unique generated result file with a supported FITS extension.

    Raises:
        RuntimeError: Siril did not create exactly one recognizable result file.
    """
    matching_output_paths = [
        candidate_output_path
        for output_filename_extension in (".fit", ".fits", ".fts")
        if (
            candidate_output_path := workspace_directory_path
            / f"result{output_filename_extension}"
        ).is_file()
    ]
    if len(matching_output_paths) != 1:
        raise RuntimeError("Siril did not create result.fit")
    return matching_output_paths[0]


def _validate_fits_output_path(output_filesystem_path: Path) -> None:
    """Check that the generated FITS file can be accepted as an image result.

    Args:
        output_filesystem_path: Generated workspace file to inspect before publication.

    Raises:
        RuntimeError: The output is missing, unreadable, non-image, or not 32-bit float FITS.
    """
    if not output_filesystem_path.is_file():
        raise RuntimeError("Siril did not create an output file")
    try:
        with fits.open(
            output_filesystem_path, mode="readonly", memmap=True, do_not_scale_image_data=True
        ) as opened_fits_hdus:
            if not opened_fits_hdus:
                raise ValueError("FITS file has no HDU")
            primary_hdu_header = opened_fits_hdus[0].header
            primary_hdu_data = opened_fits_hdus[0].data
            if primary_hdu_data is None:
                raise ValueError("FITS file has no image data")
            output_image_shape = tuple(primary_hdu_data.shape)
            output_image_dtype = primary_hdu_data.dtype
            fits_bitpix_value = primary_hdu_header.get("BITPIX")
            del primary_hdu_data
    except Exception as fits_read_error:
        raise RuntimeError("Siril produced invalid FITS output") from fits_read_error
    if len(output_image_shape) not in (2, 3) or min(output_image_shape) <= 0:
        raise RuntimeError("Siril output must be a non-empty image")
    if (
        fits_bitpix_value != FITS_FLOAT32_BITPIX
        or output_image_dtype.kind != FITS_FLOAT32_DTYPE_KIND
        or output_image_dtype.itemsize != FITS_FLOAT32_ITEM_SIZE_BYTES
    ):
        raise RuntimeError("Siril output must be 32-bit float FITS")


def _select_supported_image_hdu(fits_hdu_sequence: fits.HDUList) -> fits.PrimaryHDU | fits.ImageHDU | fits.CompImageHDU:
    """Select the first supported non-empty FITS image HDU.

    Args:
        fits_hdu_sequence: Opened FITS HDU sequence to inspect.

    Returns:
        First mono or RGB image HDU.

    Raises:
        ValueError: No non-empty mono or RGB image is present.
    """
    for opened_image_hdu in fits_hdu_sequence:
        if isinstance(opened_image_hdu, (fits.PrimaryHDU, fits.ImageHDU, fits.CompImageHDU)):
            opened_image_shape = opened_image_hdu.shape
            if (len(opened_image_shape) == 2 or len(opened_image_shape) == 3 and opened_image_shape[0] == 3) and min(
                opened_image_shape
            ) > 0:
                return opened_image_hdu
    raise ValueError("Expected a mono or RGB FITS image HDU")


def _publish_no_overwrite(
    staged_result_filesystem_path: Path,
    published_target_filesystem_path: Path,
) -> None:
    """Publish a completed result without replacing an existing file.

    Args:
        staged_result_filesystem_path: Validated result file inside the task workspace.
        published_target_filesystem_path: Destination path that must remain unoccupied.

    Raises:
        FileExistsError: The destination exists before publication or appears during the copy.
    """
    _ensure_target_available(published_target_filesystem_path)
    try:
        os.link(staged_result_filesystem_path, published_target_filesystem_path)
        return
    except FileExistsError as existing_target_error:
        raise FileExistsError("Target already exists") from existing_target_error
    except OSError:
        pass
    _ensure_target_available(published_target_filesystem_path)
    try:
        published_target_stream = published_target_filesystem_path.open("xb")
    except FileExistsError as concurrent_target_error:
        raise FileExistsError("Target already exists") from concurrent_target_error
    opened_target_stat = os.fstat(published_target_stream.fileno())
    try:
        with (
            published_target_stream,
            staged_result_filesystem_path.open("rb") as staged_result_stream,
        ):
            shutil.copyfileobj(staged_result_stream, published_target_stream, RESULT_COPY_BUFFER_BYTES)
            published_target_stream.flush()
            os.fsync(published_target_stream.fileno())
    except BaseException as original_publication_failure:
        try:
            current_target_stat = published_target_filesystem_path.lstat()
            if stat.S_ISREG(current_target_stat.st_mode) and (
                current_target_stat.st_dev,
                current_target_stat.st_ino,
            ) == (opened_target_stat.st_dev, opened_target_stat.st_ino):
                published_target_filesystem_path.unlink()
        except OSError as cleanup_filesystem_error:
            original_publication_failure.add_note(
                f"Target cleanup failed: {type(cleanup_filesystem_error).__name__}"
            )
        raise


class SirilFrameAdapter:
    """Collect trusted node operations for one serialized CLI exchange."""

    def __init__(self) -> None:
        """Start with no commands for this frame."""
        self.frame_operation_commands: list[tuple[str, ...]] = []
        self.file_input_identifiers: tuple[str, ...] = ()

    def run_file_command(self, operation_command_name: str, *input_port_identifiers: str) -> None:
        """Bind ordered input ports to a command that writes its own output.

        Args:
            operation_command_name: Trusted file command.
            input_port_identifiers: Input ports in command order.
        """
        self.file_input_identifiers = input_port_identifiers
        self.run_frame_command(operation_command_name, *(f"channel{channel_position_index}.fit" for channel_position_index in range(len(input_port_identifiers))))

    def run_frame_command(self, operation_command_name: str, *operation_argument_values: str | float | None) -> None:
        """Append a validated operation, retaining numeric zero.

        Args:
            operation_command_name: Fixed command supplied by node code.
            operation_argument_values: Ordered options and numeric parameters.
        """
        operation_command_tokens = (operation_command_name, *(str(operation_argument_value) for operation_argument_value in operation_argument_values if operation_argument_value is not None))
        _render_operation_command(operation_command_tokens)
        self.frame_operation_commands.append(operation_command_tokens)


class SirilCommandDriver:
    """Run fixed Siril operations using one previously validated local executable."""

    def __init__(self, executable_filesystem_path: Path) -> None:
        """Bind subsequent operations to the selected executable.

        Args:
            executable_filesystem_path: Previously validated local Siril CLI executable path.
        """
        self.executable_filesystem_path = executable_filesystem_path

    @contextmanager
    def open_image_frame(
        self,
        frame_paths_by_port: dict[str, Path],
        target_filesystem_path: Path,
        operation_cancellation_callback: Callable[[], None],
        input_generation_key: object,
        frame_reader_callback: Callable[[Path], numpy.ndarray],
        frame_writer_callback: Callable[[Path, numpy.ndarray], None],
    ) -> Iterator[SirilFrameAdapter]:
        """Exchange a single frame through the resident FITS worker.

        Args:
            frame_paths_by_port: Leased paths keyed by input port.
            target_filesystem_path: Unpublished result.
            operation_cancellation_callback: Interrupt checkpoint.
            input_generation_key: Immutable input reference used for hot edits.
            frame_reader_callback: SDK reader returning HWC float32.
            frame_writer_callback: SDK writer accepting HWC float32.
        """
        frame_command_adapter = SirilFrameAdapter()
        yield frame_command_adapter
        operation_cancellation_callback()

        def read_input_batch() -> numpy.ndarray:
            """Decode the current input only on a cache miss."""
            (source_filesystem_path,) = frame_paths_by_port.values()
            return frame_reader_callback(source_filesystem_path)[None]

        def read_channel_planes() -> Iterator[numpy.ndarray]:
            """Decode aligned monochrome planes one at a time."""
            for channel_port_identifier in frame_command_adapter.file_input_identifiers:
                operation_cancellation_callback()
                yield frame_reader_callback(frame_paths_by_port[channel_port_identifier])

        decoded_result_pixels = siril_image_exchange_adapter.run_frame_exchange(
            self.executable_filesystem_path, read_input_batch,
            tuple(frame_command_adapter.frame_operation_commands),
            operation_cancellation_callback, input_generation_key, IMAGE_OPERATION_TIMEOUT_SECONDS,
            channel_reader_callback=read_channel_planes if frame_command_adapter.file_input_identifiers else None,
        )
        operation_cancellation_callback()
        frame_writer_callback(target_filesystem_path, decoded_result_pixels[0])

    def is_rgb_image(self, source_filesystem_path: Path) -> bool:
        """Identify a channel-first RGB image without scaling stored samples.

        Args:
            source_filesystem_path: Local working image file to inspect.

        Returns:
            Whether the first supported image HDU is RGB. Mono images have two axes.
        """
        with fits.open(
            source_filesystem_path,
            mode="readonly",
            memmap=True,
            do_not_scale_image_data=True,
        ) as opened_fits_hdus:
            return len(_select_supported_image_hdu(opened_fits_hdus).shape) == 3

    def run_image_operation(
        self,
        source_filesystem_path: Path,
        target_filesystem_path: Path,
        *,
        siril_operation_tokens: tuple[str, ...],
        operation_cancellation_callback: Callable[[], None],
    ) -> None:
        """Run one fixed operation on a single image in an isolated task directory.

        Args:
            source_filesystem_path: Local source image path that must remain unchanged.
            target_filesystem_path: Destination path for the published operation result.
            siril_operation_tokens: Validated Siril operation name and positional arguments.
            operation_cancellation_callback: Callable polled to abort before and after Siril execution.

        Raises:
            TypeError: The cancellation callback is not callable.
            RuntimeError: The source changes or Siril produces an invalid result.
        """
        if not callable(operation_cancellation_callback):
            raise TypeError("cancel must be callable")
        validated_operation_command = _render_operation_command(siril_operation_tokens)
        resolved_source_filesystem_path = _resolve_local_input_path(source_filesystem_path)
        resolved_target_filesystem_path = _resolve_local_destination_path(
            target_filesystem_path, resolved_source_filesystem_path
        )
        original_source_identity = _read_file_identity(resolved_source_filesystem_path)
        operation_cancellation_callback()

        isolated_workspace_path = Path(tempfile.mkdtemp(prefix="astrophoto-siril-")).resolve()
        try:
            siril_command_sequence = _build_image_command_sequence(
                resolved_source_filesystem_path,
                isolated_workspace_path / "result",
                validated_operation_command,
            )
            session.run_siril_commands(
                self.executable_filesystem_path,
                siril_command_sequence,
                cancellation_check_callback=operation_cancellation_callback,
                operation_timeout_seconds=IMAGE_OPERATION_TIMEOUT_SECONDS,
            )
            operation_cancellation_callback()
            if _read_file_identity(resolved_source_filesystem_path) != original_source_identity:
                raise RuntimeError("Source image changed during Siril processing")
            generated_result_path = _locate_siril_output_path(isolated_workspace_path)
            _validate_fits_output_path(generated_result_path)
            _publish_no_overwrite(generated_result_path, resolved_target_filesystem_path)
        finally:
            remove_workspace_directory(isolated_workspace_path)

    def run_autostretch_operation(
        self,
        source_filesystem_path: Path,
        target_filesystem_path: Path,
        *,
        shadows_clipping_value: float,
        target_background_value: float,
        is_linked_channels: bool,
        operation_cancellation_callback: Callable[[], None],
    ) -> None:
        """Run the Siril stretch command on a working image.

        Args:
            source_filesystem_path: Local source image path that must remain unchanged.
            target_filesystem_path: Destination path for the published stretched image.
            shadows_clipping_value: Finite shadows clipping position passed to autostretch.
            target_background_value: Normalized target background in the closed interval [0, 1].
            is_linked_channels: Whether RGB channels are stretched with linked scaling.
            operation_cancellation_callback: Callable polled to abort before and after Siril execution.

        Raises:
            TypeError: The link flag or cancellation callback has the wrong type.
            ValueError: A numeric argument is non-finite or the target background is out of range.
        """
        shadows_clip_sigma = validate_finite_number(
            "shadowsclip", shadows_clipping_value, expected_type_description="a finite number"
        )
        target_background_level = validate_finite_number(
            "targetbg", target_background_value, expected_type_description="a finite number"
        )
        if not 0.0 <= target_background_level <= 1.0:
            raise ValueError("targetbg must be between 0 and 1")
        siril_operation_tokens: tuple[str, ...] = ("autostretch",)
        if ensure_boolean_value("linked", is_linked_channels):
            siril_operation_tokens += ("-linked",)
        siril_operation_tokens += (
            repr(shadows_clip_sigma),
            repr(target_background_level),
        )
        self.run_image_operation(
            source_filesystem_path,
            target_filesystem_path,
            siril_operation_tokens=siril_operation_tokens,
            operation_cancellation_callback=operation_cancellation_callback,
        )
