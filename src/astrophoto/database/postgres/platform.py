"""Isolate Windows-specific PostgreSQL process and credential operations."""

import ctypes
import os
import stat
import subprocess
from collections.abc import Callable, Mapping
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from ...core.filesystem.paths import resolve_checked_path

POSTGRES_SERVER_TOOLS = ("postgres", "pg_ctl")
POSTGRES_INITIALIZATION_TOOLS = (*POSTGRES_SERVER_TOOLS, "initdb")
POSTGRES_TOOL_NAMES = (*POSTGRES_INITIALIZATION_TOOLS, "pg_dump", "pg_restore")
_POSTGRES_COMMAND_GRACE_SECONDS = 5
_WINDOWS_DATA_BUFFER_CLASS = type(
    "WindowsDataBuffer",
    (ctypes.Structure,),
    {"_fields_": [("size", ctypes.c_ulong), ("data", ctypes.c_void_p)]},
)


def resolve_local_app_data_directory() -> Path:
    """Resolve the Windows local application data directory.

    Returns:
        The user-scoped directory that stores local application state.

    Raises:
        RuntimeError: The Windows local application data variable is unavailable.
    """
    expanded_user_directory = os.path.expandvars("%LOCALAPPDATA%")
    if expanded_user_directory == "%LOCALAPPDATA%":
        raise RuntimeError("LOCALAPPDATA is unavailable")
    return Path(expanded_user_directory)


def resolve_credential_directory() -> Path:
    """Resolve the user-scoped PostgreSQL credential directory.

    Returns:
        The directory holding DPAPI-protected PostgreSQL credential records.
    """
    return resolve_local_app_data_directory() / "AstroPhoto" / "credentials"


def resolve_postgres_tools(required_tool_names: tuple[str, ...] = POSTGRES_TOOL_NAMES) -> dict[str, Path]:
    """Locate the executables required by the calling operation.

    Args:
        required_tool_names: Server, initialization or archive tools. Diagnostics inspect all tools.

    Returns:
        Executable paths keyed by PostgreSQL tool name.

    Raises:
        FileNotFoundError: A required executable is absent, empty or not a regular file.
    """
    try:
        embedded_postgres_package = distribution("embedded-postgres")
    except PackageNotFoundError as missing_distribution_error:
        raise FileNotFoundError("Embedded PostgreSQL is unavailable") from missing_distribution_error
    postgres_binary_directory = Path(embedded_postgres_package.locate_file("embedded_postgres/pginstall/bin"))
    postgres_tool_paths_by_name = {
        postgres_tool_name: resolve_checked_path(postgres_binary_directory / f"{postgres_tool_name}.exe")
        for postgres_tool_name in required_tool_names
    }
    for postgres_tool_path in postgres_tool_paths_by_name.values():
        try:
            postgres_file_stat = postgres_tool_path.stat()
        except FileNotFoundError as missing_tool_error:
            raise FileNotFoundError(postgres_tool_path.name) from missing_tool_error
        if not stat.S_ISREG(postgres_file_stat.st_mode) or not postgres_file_stat.st_size:
            raise FileNotFoundError(postgres_tool_path.name)
    return postgres_tool_paths_by_name


def convert_user_payload(credential_payload_bytes: bytes, *, should_encrypt_payload: bool) -> bytes:
    """Protect or recover bytes for the current Windows user without displaying UI.

    Args:
        credential_payload_bytes: Credential record bytes to protect or recover.
        should_encrypt_payload: Encrypt the bytes when true; otherwise decrypt them.

    Returns:
        Protected or recovered credential record bytes.

    Raises:
        OSError: Windows cannot protect or recover the credential record.
    """
    windows_cryptography_api = ctypes.WinDLL("crypt32", use_last_error=True)
    selected_protection_operation = (
        windows_cryptography_api.CryptProtectData if should_encrypt_payload else windows_cryptography_api.CryptUnprotectData
    )
    credential_payload_buffer = ctypes.create_string_buffer(credential_payload_bytes)
    source_data_buffer = _WINDOWS_DATA_BUFFER_CLASS(len(credential_payload_bytes), ctypes.addressof(credential_payload_buffer))
    protected_result_buffer = _WINDOWS_DATA_BUFFER_CLASS()
    if not selected_protection_operation(
        ctypes.byref(source_data_buffer),
        None,
        None,
        None,
        None,
        1,
        ctypes.byref(protected_result_buffer),
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(protected_result_buffer.data, protected_result_buffer.size)
    finally:
        ctypes.memset(protected_result_buffer.data, 0, protected_result_buffer.size)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(protected_result_buffer.data))


def run_postgres_command(
    postgres_command_parts: list[str | Path],
    command_timeout_seconds: int | None,
    *,
    stdin_prompt_bytes: bytes | None = None,
    additional_environment_map: Mapping[str, str] | None = None,
    is_error_output_captured: bool = False,
    should_raise_on_error: bool = False,
    streamed_output_path: Path | None = None,
    output_admission_callback: Callable[[int], None] | None = None,
) -> int:
    """Run a packaged PostgreSQL executable with platform subprocess containment.

    Args:
        postgres_command_parts: Executable path and arguments to launch.
        command_timeout_seconds: Command timeout in seconds, or no timeout when omitted.
        stdin_prompt_bytes: Prompt response bytes written to the child process.
        additional_environment_map: Child-only environment values added after libpq filtering.
        is_error_output_captured: Capture stderr instead of discarding it.
        should_raise_on_error: Raise when the child process exits unsuccessfully.
        streamed_output_path: Private dump destination when streaming.
        output_admission_callback: Authorize each actual output block.

    Returns:
        The child process exit status.

    Raises:
        subprocess.CalledProcessError: The child exits unsuccessfully and raising is requested.
        TimeoutError: The child exceeds the configured timeout.
    """
    process_environment_map = {
        inherited_environment_key: inherited_environment_value
        for inherited_environment_key, inherited_environment_value in os.environ.items()
        if not inherited_environment_key.upper().startswith("PG")
    }
    if additional_environment_map:
        process_environment_map.update(additional_environment_map)
    if stdin_prompt_bytes:
        # PostgreSQL's Windows simple_prompt selects redirected stdin in this mode.
        process_environment_map["OSTYPE"] = "msys"
    platform_creation_flags = subprocess.CREATE_NO_WINDOW
    error_output_target = subprocess.PIPE if is_error_output_captured else subprocess.DEVNULL
    # Give pg_ctl time to report its own timeout before terminating the child.
    effective_timeout_seconds = None if command_timeout_seconds is None else command_timeout_seconds + _POSTGRES_COMMAND_GRACE_SECONDS
    if streamed_output_path is not None:
        if not output_admission_callback:
            raise ValueError("Missing dump output budget")
        with (
            streamed_output_path.open("xb") as archive_output_stream,
            subprocess.Popen(
                postgres_command_parts,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=platform_creation_flags,
                env=process_environment_map,
            ) as database_dump_process,
        ):
            try:
                while archive_block_bytes := database_dump_process.stdout.read(1024 * 1024):
                    output_admission_callback(len(archive_block_bytes))
                    archive_output_stream.write(archive_block_bytes)
                archive_output_stream.flush()
                os.fsync(archive_output_stream.fileno())
                database_exit_code = database_dump_process.wait(timeout=effective_timeout_seconds)
                if database_exit_code:
                    raise subprocess.CalledProcessError(database_exit_code, postgres_command_parts)
                return database_exit_code
            except BaseException:
                if database_dump_process.poll() is None:
                    database_dump_process.kill()
                raise
    try:
        return subprocess.run(
            postgres_command_parts,
            input=stdin_prompt_bytes,
            stdin=None if stdin_prompt_bytes else subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=error_output_target,
            creationflags=platform_creation_flags,
            timeout=effective_timeout_seconds,
            env=process_environment_map,
            check=should_raise_on_error,
        ).returncode
    except subprocess.TimeoutExpired as command_timeout_error:
        raise TimeoutError("PostgreSQL command timed out") from command_timeout_error
