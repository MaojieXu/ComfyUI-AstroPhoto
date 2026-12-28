"""Discover GraXpert and query its versioned command line interface."""

import os
import re
import shutil
import sys
import threading
import time
from collections.abc import Callable, Sequence
from functools import lru_cache
from pathlib import Path

from astrophoto.nodes.processes import ManagedProcessOptions, start_managed_process


def detect_graxpert_executable() -> Path | None:
    """Find a packaged installation without starting a process."""
    detected_program_path = shutil.which("GraXpert") or shutil.which("graxpert")
    if detected_program_path:
        return Path(detected_program_path)
    candidate_executable_paths = [
        Path(os.environ["LOCALAPPDATA"]) / "Programs" / "GraXpert" / "GraXpert.exe" if os.environ.get("LOCALAPPDATA") else None,
        Path(os.environ["ProgramFiles"]) / "GraXpert" / "GraXpert.exe" if os.environ.get("ProgramFiles") else None,
        Path("/Applications/GraXpert.app/Contents/MacOS/GraXpert") if sys.platform == "darwin" else None,
    ]
    return next(
        (
            candidate_program_path
            for candidate_program_path in candidate_executable_paths
            if candidate_program_path and candidate_program_path.is_file()
        ),
        None,
    )


def run_graxpert_command(
    executable_file_path: Path,
    program_command_arguments: Sequence[str],
    working_directory_path: Path,
    operation_timeout_seconds: int = 45,
    operation_cancellation_callback: Callable[[], None] | None = None,
) -> str:
    """Read bounded CLI logs while keeping cancellation responsive.

    Args:
        executable_file_path: Selected GraXpert installation.
        program_command_arguments: Internal operation arguments only.
        working_directory_path: Private exchange or program directory.
        operation_timeout_seconds: Wall time limit.
        operation_cancellation_callback: SDK checkpoint.
    """
    managed_process_session = start_managed_process(
        ManagedProcessOptions(
            [str(executable_file_path), "--cli", *program_command_arguments],
            working_directory_path,
            os.environ.copy(),
            has_output_pipe=True,
            should_merge_errors=True,
        )
    )
    program_response_buffer = bytearray()

    def read_program_output() -> None:
        """Keep only the last part of the merged stdout and stderr stream."""
        process_output_stream = managed_process_session.process_output_stream
        if process_output_stream is not None:
            while output_chunk_bytes := process_output_stream.read(16384):
                program_response_buffer.extend(output_chunk_bytes)
                del program_response_buffer[:-262144]

    output_reader_thread = threading.Thread(target=read_program_output, daemon=True)
    operation_deadline_seconds = time.monotonic() + operation_timeout_seconds
    try:
        output_reader_thread.start()
        while managed_process_session.read_exit_status() is None:
            if operation_cancellation_callback:
                operation_cancellation_callback()
            if time.monotonic() >= operation_deadline_seconds:
                raise TimeoutError("GraXpert timed out")
            time.sleep(0.1)
        if managed_process_session.read_exit_status() != 0:
            raise RuntimeError("GraXpert failed. Check the selected model and GraXpert logs.")
    finally:
        try:
            if managed_process_session.read_exit_status() is None:
                managed_process_session.stop_process_tree()
                managed_process_session.wait_for_exit()
            if output_reader_thread.ident is not None:
                output_reader_thread.join(timeout=2)
        finally:
            managed_process_session.close_process_session()
    return program_response_buffer.decode("utf-8", errors="replace")


@lru_cache(maxsize=8)
def _read_graxpert_version(executable_file_path: Path, program_modified_ns: int, program_size_bytes: int) -> str:
    """Reuse successful validation only while the file identity remains unchanged.

    Args:
        executable_file_path: Candidate application.
        program_modified_ns: Modification time cache key.
        program_size_bytes: Installation size cache key.
    """
    version_response_text = run_graxpert_command(executable_file_path, ["--version"], executable_file_path.parent)
    program_version_match = re.search(r"GraXpert version:\s*(4\.\d+\.\d+)", version_response_text)
    if not program_version_match:
        raise ValueError("GraXpert 4 required")
    return program_version_match.group(1)


def validate_graxpert_executable(candidate_executable_path: Path) -> tuple[str, str | None]:
    """Identify a supported executable.

    Args:
        candidate_executable_path: Detected or manually selected program.
    """
    try:
        if not candidate_executable_path.is_file():
            return "not_found", None
        if (
            not candidate_executable_path.is_absolute()
            or candidate_executable_path.name.casefold() != ("graxpert.exe" if os.name == "nt" else "graxpert")
            or (os.name == "nt" and (candidate_executable_path.is_symlink() or len(candidate_executable_path.resolve().drive) != 2))
        ):
            return "invalid", None
        program_file_status = candidate_executable_path.stat()
        return "ready", _read_graxpert_version(candidate_executable_path, program_file_status.st_mtime_ns, program_file_status.st_size)
    except (OSError, RuntimeError, ValueError):
        return "invalid", None
