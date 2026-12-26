"""Process ownership checks for PostgreSQL launched under a library lock."""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import psutil

from ...core.filesystem.operations import read_bounded_file
from ...core.filesystem.paths import resolve_checked_path
from .credentials import read_directory_identity

_POSTMASTER_START_TOLERANCE_SECONDS = 5
_MAX_POSTMASTER_PID_BYTES = 8192
_MAX_LAUNCH_TOKEN_BYTES = 32


@dataclass(frozen=True, slots=True)
class PostgresProcessRecord:
    """Capture process identities that must still agree before shutdown."""

    postgres_process_identifier: int
    process_creation_time_seconds: float
    postgres_directory_identity: tuple[int, int]
    postgres_listener_port: int
    postgres_launch_token: str


def inspect_postgres_process(postgres_data_directory: Path, postgres_executable_path: Path) -> PostgresProcessRecord | None:
    """Match the live process against the PID file and its launch token.

    Args:
        postgres_data_directory: PostgreSQL cluster data directory.
        postgres_executable_path: Packaged PostgreSQL server executable.

    Returns:
        Verified process identity, or no handle when the recorded process is absent.

    Raises:
        ValueError: The PID file, process identity or data directory is invalid.
    """
    process_identifier_file_path = resolve_checked_path(postgres_data_directory / "postmaster.pid")
    try:
        process_identifier_lines = read_bounded_file(process_identifier_file_path, _MAX_POSTMASTER_PID_BYTES).splitlines()
    except FileNotFoundError:
        return None
    if len(process_identifier_lines) < 4 or (postgres_process_identifier := int(process_identifier_lines[0])) <= 0:
        raise ValueError("Incomplete postmaster identity")
    postmaster_start_time_seconds = int(process_identifier_lines[2])
    postgres_listener_port = int(process_identifier_lines[3])
    try:
        operating_system_process = psutil.Process(postgres_process_identifier)
        process_creation_time_seconds = operating_system_process.create_time()
        process_argument_values = operating_system_process.cmdline()
        running_executable_path = Path(operating_system_process.exe())
    except psutil.NoSuchProcess:
        return None  # PostgreSQL checks stale PID files itself.
    except psutil.AccessDenied as process_access_error:
        raise PermissionError("Cannot inspect PostgreSQL process") from process_access_error
    launch_marker_path = resolve_checked_path(postgres_data_directory.parent / "launch")
    postgres_launch_token = UUID(read_bounded_file(launch_marker_path, _MAX_LAUNCH_TOKEN_BYTES).decode("ascii")).hex
    if (
        running_executable_path != postgres_executable_path
        or abs(process_creation_time_seconds - postmaster_start_time_seconds) > _POSTMASTER_START_TOLERANCE_SECONDS
        or f"cluster_name=ap_{postgres_launch_token}" not in process_argument_values
    ):
        raise ValueError("Unrecognized PostgreSQL process")
    data_directory_index = process_argument_values.index("-D") if "-D" in process_argument_values else -1
    if (
        data_directory_index < 0
        or data_directory_index + 1 >= len(process_argument_values)
        or Path(process_argument_values[data_directory_index + 1]) != postgres_data_directory
    ):
        raise ValueError("Unexpected PostgreSQL data directory")
    return PostgresProcessRecord(
        postgres_process_identifier,
        process_creation_time_seconds,
        read_directory_identity(postgres_data_directory),
        postgres_listener_port,
        postgres_launch_token,
    )
