"""Reuse one Windows Siril CLI process through named pipes."""

from __future__ import annotations

import atexit
import math
import os
import queue
import re
import stat
import tempfile
import threading
import time
import uuid
from _thread import LockType
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from astrophoto.nodes.processes import ManagedProcessOptions, ManagedProcessSession, start_managed_process

from .workspace import remove_workspace_directory

SIRIL_SESSION_DIRECTORY_PREFIX = "siril-session-"
_POLL_INTERVAL_SECONDS = 0.05
_PROCESS_STOP_TIMEOUT_SECONDS = 5.0
_READER_JOIN_TIMEOUT_SECONDS = 0.1
_PIPE_READ_CHUNK_BYTES = 65536
_CLOSED_PIPE_DESCRIPTOR = -1
_SIRIL_INITIALIZATION_CONFIG_BYTES = b"[core]\nforce_16bit=false\n"
_SIRIL_STATUS_LINE_PATTERN = re.compile(r"status\s*:\s*(.*)")

_session_access_lock = threading.Lock()
_SHARED_PIPE_SESSION_SLOTS: list[_SirilCommandPipeSession | None] = [None]


def build_isolated_siril_environment(
    workspace_directory_path: Path,
) -> dict[str, str]:
    """Build the isolated environment used by each Siril process.

    Args:
        workspace_directory_path: Private directory that receives transient user and cache files.

    Returns:
        Environment variable mapping with user and cache locations redirected to the workspace.
    """
    isolated_environment_values = os.environ.copy()
    session_workspace_text = str(workspace_directory_path)
    for environment_variable_name in (
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "XDG_DATA_HOME",
        "XDG_CONFIG_HOME",
        "XDG_CACHE_HOME",
        "TEMP",
        "TMP",
    ):
        isolated_environment_values[environment_variable_name] = session_workspace_text
    return isolated_environment_values


def _validate_finite_timeout_seconds(operation_timeout_seconds: float) -> float:
    """Reject invalid execution budgets before starting a command.

    Args:
        operation_timeout_seconds: Requested positive timeout budget in seconds.

    Returns:
        Finite positive timeout in seconds.

    Raises:
        ValueError: The timeout is non-finite or not positive.
    """
    validated_timeout_seconds = float(operation_timeout_seconds)
    if not math.isfinite(validated_timeout_seconds) or validated_timeout_seconds <= 0.0:
        raise ValueError("timeout must be positive and finite")
    return validated_timeout_seconds


def _validate_siril_command_lines(siril_command_lines: tuple[str, ...]) -> None:
    """Validate command boundaries before writing to the pipe.

    Args:
        siril_command_lines: Command lines that must each fit on one response boundary.

    Raises:
        ValueError: No commands are supplied or a command contains a line break.
    """
    if not siril_command_lines:
        raise ValueError("commands must not be empty")
    for siril_command_line in siril_command_lines:
        if not siril_command_line or any(
            forbidden_line_character in siril_command_line
            for forbidden_line_character in "\0\r\n"
        ):
            raise ValueError("commands must be single non-empty lines without line breaks")


def _parse_status_fields(siril_status_line: str) -> tuple[str, ...] | None:
    """Extract status fields from a Siril response.

    Args:
        siril_status_line: A trimmed line received from the Siril command pipe.

    Returns:
        Status fields when the line matches the status protocol, otherwise None.
    """
    status_pattern_match = _SIRIL_STATUS_LINE_PATTERN.fullmatch(siril_status_line)
    if status_pattern_match is None:
        return None
    return tuple(status_pattern_match.group(1).split())


def create_remaining_time_callback(
    cancellation_check_callback: Callable[[], None],
    operation_timeout_seconds: float,
) -> Callable[[], float]:
    """Start one monotonic timeout budget for lock acquisition, startup and execution.

    Args:
        cancellation_check_callback: Callable invoked to raise when the operation is cancelled.
        operation_timeout_seconds: Validated positive budget included in timeout errors.

    Returns:
        Callback checking cancellation before reporting the remaining seconds.
    """
    deadline_monotonic_seconds = time.monotonic() + operation_timeout_seconds

    def calculate_remaining_seconds() -> float:
        """Check cancellation and raise TimeoutError when the original budget expires."""
        cancellation_check_callback()
        remaining_timeout_seconds = deadline_monotonic_seconds - time.monotonic()
        if remaining_timeout_seconds <= 0.0:
            raise TimeoutError(f"Siril session exceeded {operation_timeout_seconds:g} seconds")
        return remaining_timeout_seconds

    return calculate_remaining_seconds


def _resolve_executable_state(
    candidate_executable_path: Path,
) -> tuple[Path, tuple[int, int, int, int]]:
    """Capture file identity for deciding whether to reuse a session.

    Args:
        candidate_executable_path: Local Siril CLI path proposed for session reuse.

    Returns:
        Resolved executable path and its device, inode, size, and modification time.

    Raises:
        FileNotFoundError: The executable path cannot be resolved.
        ValueError: The path is relative or does not name a regular file.
    """
    if not candidate_executable_path.is_absolute():
        raise ValueError("executable must be an absolute path")
    resolved_executable_path = candidate_executable_path.resolve(strict=True)
    executable_stat_result = resolved_executable_path.stat()
    if not stat.S_ISREG(executable_stat_result.st_mode):
        raise ValueError("executable must be a regular file")
    return resolved_executable_path, (
        executable_stat_result.st_dev,
        executable_stat_result.st_ino,
        executable_stat_result.st_size,
        executable_stat_result.st_mtime_ns,
    )


def _connect_to_siril_pipe(
    windows_pipe_name: str,
    file_open_flags: int,
    *,
    launched_child_process: ManagedProcessSession,
    remaining_time_callback: Callable[[], float],
) -> int:
    """Connect to a named pipe exposed by the launched Siril process.

    Args:
        windows_pipe_name: Named pipe path used by the Siril process.
        file_open_flags: Operating-system read or write flags for the pipe endpoint.
        launched_child_process: Launched process whose survival is checked while retrying.
        remaining_time_callback: Check cancellation and the remaining seconds before each connection attempt.

    Returns:
        Open file descriptor for the connected pipe endpoint.

    Raises:
        RuntimeError: The Siril process exits before exposing the pipe.
        TimeoutError: The monotonic deadline elapses.
    """
    while True:
        remaining_timeout_seconds = remaining_time_callback()
        try:
            return os.open(windows_pipe_name, file_open_flags)
        except OSError as pipe_open_error:
            process_exit_code = launched_child_process.read_exit_status()
            if process_exit_code is not None:
                raise RuntimeError(
                    f"Siril session exited with exit code {process_exit_code}"
                ) from pipe_open_error
            time.sleep(min(_POLL_INTERVAL_SECONDS, remaining_timeout_seconds))


class _SirilCommandPipeSession:
    """Own one Siril command pipe and its process until shutdown."""

    def __init__(
        self,
        executable_filesystem_path: Path,
        executable_file_identity: tuple[int, int, int, int],
        workspace_directory_path: Path,
    ) -> None:
        """Initialize process and pipe state for one executable.

        Args:
            executable_filesystem_path: Validated local Siril CLI executable path.
            executable_file_identity: Device, inode, size, and modification time used for reuse checks.
            workspace_directory_path: Isolated directory owned by this command pipe session.
        """
        self.executable_filesystem_path = executable_filesystem_path
        self.executable_file_identity = executable_file_identity
        self.workspace_directory_path = workspace_directory_path
        self._child_siril_process: ManagedProcessSession | None = None
        self._input_pipe_descriptor = _CLOSED_PIPE_DESCRIPTOR
        self._output_pipe_descriptor = _CLOSED_PIPE_DESCRIPTOR
        self._response_line_queue: queue.Queue[str | None] = queue.Queue()
        self._response_reader_thread: threading.Thread | None = None
        self._reader_stop_event = threading.Event()
        self._is_session_closed = False
        self.verified_command_names: set[str] = set()
        self.idle_shutdown_timer: threading.Timer | None = None

    def cancel_idle_shutdown(self) -> None:
        """Invalidate the previous idle deadline under the session lock."""
        if self.idle_shutdown_timer is not None:
            self.idle_shutdown_timer.cancel()
            self.idle_shutdown_timer = None

    def schedule_idle_shutdown(self) -> None:
        """Release only this session after sixty uninterrupted idle seconds."""
        self.cancel_idle_shutdown()

        def close_idle_session() -> None:
            """Ignore deadlines superseded by another command batch."""
            with _session_access_lock:
                if _SHARED_PIPE_SESSION_SLOTS[0] is self and self.idle_shutdown_timer is idle_shutdown_timer:
                    _SHARED_PIPE_SESSION_SLOTS[0] = None
                    self.close_pipe_resources()

        idle_shutdown_timer = threading.Timer(60.0, close_idle_session)
        idle_shutdown_timer.daemon = True
        self.idle_shutdown_timer = idle_shutdown_timer
        idle_shutdown_timer.start()

    def start_siril_process(
        self,
        *,
        remaining_time_callback: Callable[[], float],
    ) -> None:
        """Start an owned Siril process and connect its command channel.

        Args:
            remaining_time_callback: Check cancellation and the original deadline throughout startup.

        Raises:
            RuntimeError: Siril exits or reports an error before becoming ready.
            TimeoutError: Startup exceeds the monotonic deadline.
        """
        initialization_file_path = self.workspace_directory_path / "siril.ini"
        initialization_file_path.write_bytes(_SIRIL_INITIALIZATION_CONFIG_BYTES)
        session_pipe_prefix = rf"\\.\pipe\astrophoto-{uuid.uuid4().hex}"
        input_pipe_name = f"{session_pipe_prefix}-in"
        output_pipe_name = f"{session_pipe_prefix}-out"
        process_environment_values = build_isolated_siril_environment(
            self.workspace_directory_path
        )
        self._child_siril_process = start_managed_process(ManagedProcessOptions(
            [
                str(self.executable_filesystem_path),
                "--initfile",
                str(initialization_file_path),
                "--offline",
                "--pipe",
                "--inpipe",
                input_pipe_name,
                "--outpipe",
                output_pipe_name,
            ],
            self.workspace_directory_path,
            process_environment_values,
        ))
        binary_pipe_open_mode = getattr(os, "O_BINARY", 0)
        self._output_pipe_descriptor = _connect_to_siril_pipe(
            output_pipe_name,
            os.O_RDONLY | binary_pipe_open_mode,
            launched_child_process=self._child_siril_process,
            remaining_time_callback=remaining_time_callback,
        )
        self._input_pipe_descriptor = _connect_to_siril_pipe(
            input_pipe_name,
            os.O_WRONLY | binary_pipe_open_mode,
            launched_child_process=self._child_siril_process,
            remaining_time_callback=remaining_time_callback,
        )
        self._response_reader_thread = threading.Thread(
            target=self._read_response_lines,
            name="astrophoto-siril-pipe",
            daemon=True,
        )
        self._response_reader_thread.start()
        while True:
            stripped_response_text = self._read_response_line(remaining_time_callback)
            if stripped_response_text == "ready":
                return
            parsed_status_fields = _parse_status_fields(stripped_response_text)
            if parsed_status_fields is None:
                continue
            if parsed_status_fields and parsed_status_fields[0] == "error":
                raise RuntimeError("Siril session reported an error before ready")
            raise RuntimeError("Siril session reported an unexpected status before ready")

    def has_matching_executable_state(
        self,
        candidate_executable_path: Path,
        candidate_executable_identity: tuple[int, int, int, int],
    ) -> bool:
        """Check whether the cached session matches the requested executable state.

        Args:
            candidate_executable_path: Resolved executable path requested by the caller.
            candidate_executable_identity: Current device, inode, size, and modification time.

        Returns:
            True when the session already owns the requested executable state.
        """
        return (
            self.executable_filesystem_path == candidate_executable_path
            and self.executable_file_identity == candidate_executable_identity
        )

    def is_process_running(self) -> bool:
        """Report whether the owned child process is still running.

        Returns:
            True when the child process has not exited.
        """
        child_siril_process = self._child_siril_process
        if child_siril_process is None:
            return False
        try:
            return child_siril_process.read_exit_status() is None
        except OSError:
            return False

    def _read_response_lines(self) -> None:
        """Feed response lines from the output pipe to waiting commands."""
        output_pipe_descriptor = self._output_pipe_descriptor
        pending_response_bytes = bytearray()
        while not self._reader_stop_event.is_set():
            try:
                received_byte_chunk = os.read(output_pipe_descriptor, _PIPE_READ_CHUNK_BYTES)
            except OSError:
                break
            if not received_byte_chunk:
                break
            pending_response_bytes.extend(received_byte_chunk)
            while True:
                newline_byte_offset = pending_response_bytes.find(b"\n")
                if newline_byte_offset < 0:
                    break
                raw_response_line = pending_response_bytes[:newline_byte_offset]
                del pending_response_bytes[: newline_byte_offset + 1]
                self._response_line_queue.put(
                    raw_response_line.decode(
                        "utf-8", errors="replace"
                    ).rstrip("\r")
                )
        if (
            pending_response_bytes
            and not self._reader_stop_event.is_set()
        ):
            self._response_line_queue.put(
                pending_response_bytes.decode("utf-8", errors="replace").rstrip("\r")
            )
        self._response_line_queue.put(None)

    def _read_response_line(
        self,
        remaining_time_callback: Callable[[], float],
    ) -> str:
        """Wait for the next response within the remaining command budget.

        Args:
            remaining_time_callback: Check cancellation and the remaining seconds before each queue wait.

        Returns:
            One response line with surrounding whitespace removed.

        Raises:
            RuntimeError: The process exits or closes its output pipe before responding.
            TimeoutError: The monotonic deadline elapses.
        """
        while True:
            remaining_timeout_seconds = remaining_time_callback()
            try:
                received_response_line = self._response_line_queue.get(
                    timeout=min(
                        _POLL_INTERVAL_SECONDS, remaining_timeout_seconds
                    )
                )
            except queue.Empty:
                continue
            if received_response_line is None:
                child_siril_process = self._child_siril_process
                process_exit_code = (
                    child_siril_process.read_exit_status()
                    if child_siril_process is not None
                    else None
                )
                if process_exit_code is not None:
                    raise RuntimeError(
                        f"Siril session exited with exit code {process_exit_code}"
                    )
                raise RuntimeError("Siril session closed its output pipe")
            return received_response_line.strip()

    def _write_siril_command(
        self,
        siril_command_line: str,
        *,
        remaining_time_callback: Callable[[], float],
    ) -> None:
        """Send a single command line to the running Siril instance.

        Args:
            siril_command_line: Validated single-line Siril command.
            remaining_time_callback: Check cancellation and deadline before each write attempt.

        Raises:
            RuntimeError: The input pipe rejects a write or writes no bytes.
            TimeoutError: The monotonic deadline elapses.
        """
        encoded_command_bytes = (siril_command_line + "\n").encode("utf-8")
        written_byte_offset = 0
        while written_byte_offset < len(encoded_command_bytes):
            remaining_time_callback()
            try:
                written_byte_count = os.write(
                    self._input_pipe_descriptor,
                    encoded_command_bytes[written_byte_offset:],
                )
            except OSError as pipe_write_error:
                raise RuntimeError(
                    "Siril session input pipe write failed"
                ) from pipe_write_error
            if written_byte_count <= 0:
                raise RuntimeError("Siril session input pipe wrote no data")
            written_byte_offset += written_byte_count

    def _run_siril_command(
        self,
        siril_command_line: str,
        remaining_time_callback: Callable[[], float],
    ) -> None:
        """Write one command and wait for its completion status.

        Args:
            siril_command_line: Validated single-line Siril command to execute.
            remaining_time_callback: Check cancellation and deadline during writes and reads.

        Raises:
            RuntimeError: Siril reports an error or unexpected completion status.
        """
        self._write_siril_command(siril_command_line, remaining_time_callback=remaining_time_callback)
        siril_command_name = siril_command_line.split(maxsplit=1)[0].lower()
        requested_help_topic = siril_command_line.removeprefix("help ") if siril_command_line.startswith("help ") else None
        has_command_signature = False
        while True:
            siril_response_line = self._read_response_line(remaining_time_callback)
            parsed_status_fields = _parse_status_fields(siril_response_line.lower())
            if parsed_status_fields is None:
                if requested_help_topic:
                    help_response_text = siril_response_line.removeprefix("log:").strip().lower()
                    if (help_response_text.split(maxsplit=1)[:1] == [requested_help_topic.lower()]
                            or "can be used in a script: yes" in help_response_text):
                        has_command_signature = True
                    if "can be used in a script: no" in help_response_text:
                        raise RuntimeError(f"Siril does not allow scripting {requested_help_topic}")
                continue
            if parsed_status_fields == ("starting", siril_command_name):
                continue
            if parsed_status_fields == ("success", siril_command_name):
                if requested_help_topic and not has_command_signature:
                    raise RuntimeError(f"Siril did not report support for {requested_help_topic}")
                return
            if parsed_status_fields == ("error", siril_command_name):
                raise RuntimeError(f"Siril command failed: {requested_help_topic or siril_command_name}")
            raise RuntimeError("Siril session reported an unexpected command status")

    def run_command_batch(
        self,
        siril_command_lines: tuple[str, ...],
        *,
        cancellation_check_callback: Callable[[], None],
        remaining_time_callback: Callable[[], float],
    ) -> None:
        """Run validated commands under a shared timeout and cancellation policy.

        Args:
            siril_command_lines: Ordered command lines to execute sequentially.
            cancellation_check_callback: Cancellation-only checkpoints surrounding the batch.
            remaining_time_callback: Check cancellation and the shared deadline during commands.
        """
        cancellation_check_callback()
        for siril_command_line in siril_command_lines:
            self._run_siril_command(siril_command_line, remaining_time_callback)
        cancellation_check_callback()

    def close_pipe_resources(self) -> None:
        """Release the session's pipe, process, and workspace resources."""
        if self._is_session_closed:
            return
        self.cancel_idle_shutdown()
        self._is_session_closed = True
        self._reader_stop_event.set()
        child_siril_process = self._child_siril_process
        if child_siril_process is not None:
            if child_siril_process.read_exit_status() is None:
                child_siril_process.stop_process_tree()
            child_siril_process.wait_for_exit(_PROCESS_STOP_TIMEOUT_SECONDS)
            child_siril_process.close_process_session()
        response_reader_thread = self._response_reader_thread
        if (
            response_reader_thread is not None
            and response_reader_thread is not threading.current_thread()
        ):
            response_reader_thread.join(timeout=_READER_JOIN_TIMEOUT_SECONDS)
        for descriptor_attribute_name in (
            "_input_pipe_descriptor",
            "_output_pipe_descriptor",
        ):
            opened_pipe_descriptor = getattr(self, descriptor_attribute_name)
            if opened_pipe_descriptor >= 0:
                setattr(self, descriptor_attribute_name, _CLOSED_PIPE_DESCRIPTOR)
                with suppress(OSError):
                    os.close(opened_pipe_descriptor)
        self._response_line_queue.put(None)
        remove_workspace_directory(self.workspace_directory_path)


def acquire_operation_lock(
    operation_access_lock: LockType,
    poll_interval_seconds: float,
    remaining_time_callback: Callable[[], float],
) -> None:
    """Acquire exclusive session access within the caller's time budget.

    Args:
        operation_access_lock: Session or image exchange lock the caller must release.
        poll_interval_seconds: Longest interval between cancellation polls.
        remaining_time_callback: Check cancellation and the remaining seconds before each wait.

    Raises:
        TimeoutError: The monotonic deadline elapses before the lock is acquired.
    """
    while not operation_access_lock.acquire(timeout=min(poll_interval_seconds, remaining_time_callback())):
        pass


def run_siril_commands(
    executable_filesystem_path: Path,
    siril_command_lines: tuple[str, ...],
    *,
    cancellation_check_callback: Callable[[], None],
    operation_timeout_seconds: float,
    exchange_directory_path: Path | None = None,
) -> None:
    """Run one sequential command batch in the shared Siril pipe session.

    Args:
        executable_filesystem_path: Local Siril CLI executable used for the batch.
        siril_command_lines: Ordered single-line commands to execute.
        cancellation_check_callback: Callable polled for cancellation across the batch.
        operation_timeout_seconds: Positive finite timeout budget in seconds.
        exchange_directory_path: Private directory for relative CLI paths during this batch.

    Raises:
        ValueError: The timeout or command lines are invalid.
        RuntimeError: Siril startup or command execution fails.
        TimeoutError: The shared timeout budget elapses.
    """
    operation_timeout_seconds = _validate_finite_timeout_seconds(
        operation_timeout_seconds
    )
    _validate_siril_command_lines(siril_command_lines)
    remaining_time_callback = create_remaining_time_callback(cancellation_check_callback, operation_timeout_seconds)
    acquire_operation_lock(_session_access_lock, _POLL_INTERVAL_SECONDS, remaining_time_callback)
    try:
        remaining_time_callback()
        resolved_executable_path, executable_file_identity = (
            _resolve_executable_state(executable_filesystem_path)
        )
        active_pipe_session = _SHARED_PIPE_SESSION_SLOTS[0]
        if active_pipe_session is not None and (
            not active_pipe_session.has_matching_executable_state(
                resolved_executable_path, executable_file_identity
            )
            or not active_pipe_session.is_process_running()
        ):
            _SHARED_PIPE_SESSION_SLOTS[0] = None
            active_pipe_session.close_pipe_resources()
            active_pipe_session = None
        try:
            if active_pipe_session is None:
                workspace_directory_path = Path(
                    tempfile.mkdtemp(prefix=SIRIL_SESSION_DIRECTORY_PREFIX)
                )
                active_pipe_session = _SirilCommandPipeSession(
                    resolved_executable_path,
                    executable_file_identity,
                    workspace_directory_path,
                )
                _SHARED_PIPE_SESSION_SLOTS[0] = active_pipe_session
                active_pipe_session.start_siril_process(remaining_time_callback=remaining_time_callback)
            active_pipe_session.cancel_idle_shutdown()
            if exchange_directory_path is not None:
                for exchange_command_line in siril_command_lines:
                    required_command_name = exchange_command_line.split(maxsplit=1)[0]
                    if required_command_name not in active_pipe_session.verified_command_names:
                        active_pipe_session._run_siril_command(f"help {required_command_name}", remaining_time_callback)
                        active_pipe_session.verified_command_names.add(required_command_name)
                exchange_path_text = exchange_directory_path.resolve(strict=True).as_posix()
                session_path_text = active_pipe_session.workspace_directory_path.as_posix()
                if any(forbidden_path_character in exchange_path_text + session_path_text for forbidden_path_character in '"\r\n\0'):
                    raise ValueError("Invalid CLI workspace path")
                siril_command_lines = (f'cd "{exchange_path_text}"', *siril_command_lines, f'cd "{session_path_text}"')
            active_pipe_session.run_command_batch(
                siril_command_lines,
                cancellation_check_callback=cancellation_check_callback,
                remaining_time_callback=remaining_time_callback,
            )
            active_pipe_session.schedule_idle_shutdown()
        except BaseException:
            _SHARED_PIPE_SESSION_SLOTS[0] = None
            if active_pipe_session is not None:
                active_pipe_session.close_pipe_resources()
            raise
    finally:
        _session_access_lock.release()


def read_idle_session() -> tuple[int, Callable[[int], bool]] | None:
    """Expose the managed CLI generation to the resource manager."""
    active_pipe_session = _SHARED_PIPE_SESSION_SLOTS[0]
    child_siril_process = active_pipe_session._child_siril_process if active_pipe_session else None
    if child_siril_process is None:
        return None
    return child_siril_process.process_execution_generation, try_close_idle_session


def try_close_idle_session(expected_session_generation: int) -> bool:
    """Release a matching idle CLI without waiting on a running operation.

    Args:
        expected_session_generation: Managed generation selected for release.
    """
    if not _session_access_lock.acquire(blocking=False):
        return False
    try:
        active_pipe_session = _SHARED_PIPE_SESSION_SLOTS[0]
        if active_pipe_session is None or active_pipe_session.idle_shutdown_timer is None:
            return False
        idle_session_snapshot = read_idle_session()
        if idle_session_snapshot is None or idle_session_snapshot[0] != expected_session_generation:
            return False
        _SHARED_PIPE_SESSION_SLOTS[0] = None
        active_pipe_session.close_pipe_resources()
        return True
    finally:
        _session_access_lock.release()


def shutdown_siril_session() -> None:
    """Stop the shared Siril session and release its isolated directory."""
    with _session_access_lock:
        shared_pipe_session = _SHARED_PIPE_SESSION_SLOTS[0]
        _SHARED_PIPE_SESSION_SLOTS[0] = None
        if shared_pipe_session is not None:
            shared_pipe_session.close_pipe_resources()


atexit.register(shutdown_siril_session)
