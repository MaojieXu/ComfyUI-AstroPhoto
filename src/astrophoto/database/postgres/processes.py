"""Process ownership checks for PostgreSQL launched under a library lock."""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import psutil

from ...core.filesystem.paths import resolve_checked_path
from .credentials import read_directory_identity
from .platform import run_platform_command


@dataclass(frozen=True, slots=True)
class PostgresProcessRecord:
    """Capture process identities that must still agree before shutdown."""

    postgres_process_identifier: int
    process_creation_time: float
    postgres_directory_identity: tuple[int, int]
    postgres_listener_port: int
    postgres_launch_token: str


def run_postgres_command(
    postgres_command_parts: list[str | Path],
    command_timeout_seconds: int,
    *,
    stdin_prompt_bytes: bytes | None = None,
) -> int:
    """Run a packaged PostgreSQL executable without inherited libpq settings.

    Args:
        postgres_command_parts: Executable path and arguments to launch.
        command_timeout_seconds: Maximum command duration in seconds.
        stdin_prompt_bytes: Optional prompt response bytes written to the process.

    Returns:
        The PostgreSQL tool exit status.
    """
    return run_platform_command(
        postgres_command_parts,
        command_timeout_seconds,
        stdin_prompt_bytes=stdin_prompt_bytes,
    )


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
        process_identifier_lines = process_identifier_file_path.read_bytes().splitlines()
    except FileNotFoundError:
        return None
    if len(process_identifier_lines) < 4 or int(process_identifier_lines[0]) <= 0:
        raise ValueError("Incomplete postmaster identity")
    postgres_process_identifier = int(process_identifier_lines[0])
    process_start_timestamp = int(process_identifier_lines[2])
    postgres_listener_port = int(process_identifier_lines[3])
    try:
        operating_system_process = psutil.Process(postgres_process_identifier)
        actual_creation_time = operating_system_process.create_time()
        process_argument_values = operating_system_process.cmdline()
        running_executable_path = Path(operating_system_process.exe())
    except psutil.NoSuchProcess:
        return None  # PostgreSQL checks stale PID files itself.
    launch_marker_path = resolve_checked_path(postgres_data_directory.parent / "launch")
    postgres_launch_token = UUID(launch_marker_path.read_text(encoding="ascii")).hex
    if (
        running_executable_path != postgres_executable_path
        or abs(actual_creation_time - process_start_timestamp) > 5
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
        actual_creation_time,
        read_directory_identity(postgres_data_directory),
        postgres_listener_port,
        postgres_launch_token,
    )
