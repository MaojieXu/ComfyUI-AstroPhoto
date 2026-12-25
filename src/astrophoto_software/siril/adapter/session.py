"""Reuse one Windows Siril CLI process through named pipes."""

from __future__ import annotations

import atexit
import ctypes
import math
import os
import queue
import re
import stat
import subprocess
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from contextlib import suppress
from ctypes import wintypes
from pathlib import Path

from .workspace import remove_workspace_directory

_SESSION_DIR_PREFIX = "siril-session-"
_POLL_INTERVAL_SECONDS = 0.05
_STOP_TIMEOUT_SECONDS = 5.0
_READER_JOIN_SECONDS = 0.1
_SIRIL_INITIALIZATION_CONFIG_BYTES = b"[core]\nforce_16bit=false\n"
_WINDOWS_PROCESS_CREATION_FLAGS = (
    getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
)
_SIRIL_STATUS_LINE_PATTERN = re.compile(r"status\s*:\s*(.*)")
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9

_session_access_lock = threading.Lock()
_SHARED_PIPE_SESSION_SLOTS: list[_SirilCommandPipeSession | None] = [None]


class _WindowsJobBasicLimitLayout(ctypes.Structure):
    """Describe basic Windows process job limits for ctypes."""


_WindowsJobBasicLimitLayout._fields_ = [
    ("PerProcessUserTimeLimit", ctypes.c_int64),
    ("PerJobUserTimeLimit", ctypes.c_int64),
    ("LimitFlags", wintypes.DWORD),
    ("MinimumWorkingSetSize", ctypes.c_size_t),
    ("MaximumWorkingSetSize", ctypes.c_size_t),
    ("ActiveProcessLimit", wintypes.DWORD),
    ("Affinity", ctypes.c_size_t),
    ("PriorityClass", wintypes.DWORD),
    ("SchedulingClass", wintypes.DWORD),
]


class _WindowsJobIoCounterLayout(ctypes.Structure):
    """Mirror the Windows job I/O counters required by the limits structure."""


_WindowsJobIoCounterLayout._fields_ = [
    ("ReadOperationCount", ctypes.c_uint64),
    ("WriteOperationCount", ctypes.c_uint64),
    ("OtherOperationCount", ctypes.c_uint64),
    ("ReadTransferCount", ctypes.c_uint64),
    ("WriteTransferCount", ctypes.c_uint64),
    ("OtherTransferCount", ctypes.c_uint64),
]


class _WindowsJobExtendedLimitLayout(ctypes.Structure):
    """Pass process lifetime limits through the Windows job API."""


_WindowsJobExtendedLimitLayout._fields_ = [
    ("BasicLimitInformation", _WindowsJobBasicLimitLayout),
    ("IoInfo", _WindowsJobIoCounterLayout),
    ("ProcessMemoryLimit", ctypes.c_size_t),
    ("JobMemoryLimit", ctypes.c_size_t),
    ("PeakProcessMemoryUsed", ctypes.c_size_t),
    ("PeakJobMemoryUsed", ctypes.c_size_t),
]


class _WindowsProcessJobManager:
    """Keep child processes scoped to the lifetime of an owned job."""

    def __init__(self) -> None:
        """Prepare the Windows job handle for a new process group."""
        self._windows_kernel32_library = ctypes.WinDLL("kernel32", use_last_error=True)
        self._create_job_object_function = (
            self._windows_kernel32_library.CreateJobObjectW
        )
        self._create_job_object_function.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        self._create_job_object_function.restype = wintypes.HANDLE
        self._set_job_information_function = (
            self._windows_kernel32_library.SetInformationJobObject
        )
        self._set_job_information_function.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            wintypes.LPVOID,
            wintypes.DWORD,
        ]
        self._set_job_information_function.restype = wintypes.BOOL
        self._assign_process_function = (
            self._windows_kernel32_library.AssignProcessToJobObject
        )
        self._assign_process_function.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self._assign_process_function.restype = wintypes.BOOL
        self._terminate_job_function = (
            self._windows_kernel32_library.TerminateJobObject
        )
        self._terminate_job_function.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self._terminate_job_function.restype = wintypes.BOOL
        self._close_job_handle_function = self._windows_kernel32_library.CloseHandle
        self._close_job_handle_function.argtypes = [wintypes.HANDLE]
        self._close_job_handle_function.restype = wintypes.BOOL
        job_handle_value = self._create_job_object_function(None, None)
        if not job_handle_value:
            raise ctypes.WinError(ctypes.get_last_error())
        self._job_handle_value = job_handle_value
        try:
            limit_information_record = _WindowsJobExtendedLimitLayout()
            limit_information_record.BasicLimitInformation.LimitFlags = (
                _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            )
            if not self._set_job_information_function(
                self._job_handle_value,
                _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                ctypes.byref(limit_information_record),
                ctypes.sizeof(limit_information_record),
            ):
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            self.close_job_handle()
            raise

    def attach_process_to_job(self, launched_child_process: subprocess.Popen[bytes]) -> None:
        """Add one launched child process to this Windows job.

        Args:
            launched_child_process: Running child process whose native handle is assigned.

        Raises:
            OSError: Windows rejects the process-to-job assignment.
        """
        if not self._assign_process_function(
            self._job_handle_value, launched_child_process._handle
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def stop_assigned_processes(self) -> None:
        """Stop every process currently assigned to this Windows job."""
        if self._job_handle_value and not self._terminate_job_function(
            self._job_handle_value, 1
        ):
            raise ctypes.WinError(ctypes.get_last_error())

    def close_job_handle(self) -> None:
        """Release the native Windows job handle."""
        job_handle_value = getattr(self, "_job_handle_value", None)
        self._job_handle_value = None
        if job_handle_value and not self._close_job_handle_function(job_handle_value):
            raise ctypes.WinError(ctypes.get_last_error())


def _bind_process_to_windows_job(
    launched_child_process: subprocess.Popen[bytes],
) -> _WindowsProcessJobManager | None:
    """Bind a child process to a Windows job on supported systems.

    Args:
        launched_child_process: Running child process to keep inside an owned job.

    Returns:
        Owned Windows job manager, or None when job objects are unavailable.
    """
    if os.name != "nt":
        return None
    windows_job_manager: _WindowsProcessJobManager | None = None
    try:
        windows_job_manager = _WindowsProcessJobManager()
        windows_job_manager.attach_process_to_job(launched_child_process)
        return windows_job_manager
    except (AttributeError, OSError):
        if windows_job_manager is not None:
            with suppress(OSError):
                windows_job_manager.close_job_handle()
    return None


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
    # Siril starts its own Python runtime asynchronously. Keep its installed
    # runtime in place. Only the per-run settings and work files are transient.
    for environment_variable_name in (
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "XDG_CONFIG_HOME",
        "XDG_CACHE_HOME",
        "TEMP",
        "TMP",
    ):
        isolated_environment_values[environment_variable_name] = str(
            workspace_directory_path
        )
    if os.name == "nt":
        isolated_environment_values["XDG_DATA_HOME"] = isolated_environment_values[
            "LOCALAPPDATA"
        ]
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


def _create_timeout_error(operation_timeout_seconds: float) -> TimeoutError:
    """Build the execution timeout reported to the caller.

    Args:
        operation_timeout_seconds: Timeout budget in seconds included in the diagnostic.

    Returns:
        TimeoutError describing the exceeded Siril session budget.
    """
    return TimeoutError(
        f"Siril session exceeded {operation_timeout_seconds:g} seconds"
    )


def _parse_status_fields(siril_status_line: str) -> tuple[str, ...] | None:
    """Extract status fields from a Siril response.

    Args:
        siril_status_line: One response line emitted by the Siril command pipe.

    Returns:
        Status fields when the line matches the status protocol, otherwise None.
    """
    status_pattern_match = _SIRIL_STATUS_LINE_PATTERN.fullmatch(
        siril_status_line.strip()
    )
    if status_pattern_match is None:
        return None
    return tuple(status_pattern_match.group(1).split())


def _calculate_remaining_timeout_seconds(
    cancellation_check_callback: Callable[[], None],
    deadline_monotonic_seconds: float,
    operation_timeout_seconds: float,
) -> float:
    """Calculate the wait interval remaining before the deadline.

    Args:
        cancellation_check_callback: Callable invoked to raise when the operation is cancelled.
        deadline_monotonic_seconds: Monotonic deadline for the command budget.
        operation_timeout_seconds: Original timeout budget included in timeout errors.

    Returns:
        Positive remaining budget in seconds.

    Raises:
        TimeoutError: The monotonic deadline has elapsed.
    """
    cancellation_check_callback()
    remaining_timeout_seconds = deadline_monotonic_seconds - time.monotonic()
    if remaining_timeout_seconds <= 0.0:
        raise _create_timeout_error(operation_timeout_seconds)
    return remaining_timeout_seconds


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
    launched_child_process: subprocess.Popen[bytes],
    cancellation_check_callback: Callable[[], None],
    deadline_monotonic_seconds: float,
    operation_timeout_seconds: float,
) -> int:
    """Connect to a named pipe exposed by the launched Siril process.

    Args:
        windows_pipe_name: Named pipe path used by the Siril process.
        file_open_flags: Operating-system read or write flags for the pipe endpoint.
        launched_child_process: Launched process whose survival is checked while retrying.
        cancellation_check_callback: Callable invoked before each connection attempt.
        deadline_monotonic_seconds: Monotonic deadline for the overall command budget.
        operation_timeout_seconds: Original timeout budget included in timeout errors.

    Returns:
        Open file descriptor for the connected pipe endpoint.

    Raises:
        RuntimeError: The Siril process exits before exposing the pipe.
        TimeoutError: The monotonic deadline elapses.
    """
    while True:
        remaining_timeout_seconds = _calculate_remaining_timeout_seconds(
            cancellation_check_callback,
            deadline_monotonic_seconds,
            operation_timeout_seconds,
        )
        try:
            return os.open(windows_pipe_name, file_open_flags)
        except OSError as pipe_open_error:
            process_exit_code = launched_child_process.poll()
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
        self._child_siril_process: subprocess.Popen[bytes] | None = None
        self._windows_process_job: _WindowsProcessJobManager | None = None
        self._input_pipe_descriptor = -1
        self._output_pipe_descriptor = -1
        self._response_line_queue: queue.Queue[str | None] = queue.Queue()
        self._is_worker_channel_active = False
        self._response_reader_thread: threading.Thread | None = None
        self._reader_stop_event = threading.Event()
        self._is_session_closed = False
        self.worker_authentication_key: bytes | None = None

    def start_siril_process(
        self,
        *,
        cancellation_check_callback: Callable[[], None],
        deadline_monotonic_seconds: float,
        operation_timeout_seconds: float,
    ) -> None:
        """Start an owned Siril process and connect its command channel.

        Args:
            cancellation_check_callback: Callable polled while waiting for startup and readiness.
            deadline_monotonic_seconds: Monotonic deadline for process startup.
            operation_timeout_seconds: Original timeout budget included in timeout errors.

        Raises:
            RuntimeError: Siril exits or reports an error before becoming ready.
            TimeoutError: Startup exceeds the monotonic deadline.
        """
        initialization_file_path = self.workspace_directory_path / "siril.ini"
        initialization_file_path.write_bytes(_SIRIL_INITIALIZATION_CONFIG_BYTES)
        session_pipe_suffix = f"astrophoto-{uuid.uuid4().hex}"
        input_pipe_name = rf"\\.\pipe\{session_pipe_suffix}-in"
        output_pipe_name = rf"\\.\pipe\{session_pipe_suffix}-out"
        process_environment_values = build_isolated_siril_environment(
            self.workspace_directory_path
        )
        if self.worker_authentication_key:
            process_environment_values["ASTROPHOTO_WORKER_KEY"] = (
                self.worker_authentication_key.hex()
            )
            process_environment_values.pop("PYTHONPATH", None)
        self._child_siril_process = subprocess.Popen(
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
            cwd=self.workspace_directory_path,
            env=process_environment_values,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            shell=False,
            creationflags=_WINDOWS_PROCESS_CREATION_FLAGS,
        )
        self._windows_process_job = _bind_process_to_windows_job(
            self._child_siril_process
        )
        binary_pipe_open_mode = getattr(os, "O_BINARY", 0)
        self._output_pipe_descriptor = _connect_to_siril_pipe(
            output_pipe_name,
            os.O_RDONLY | binary_pipe_open_mode,
            launched_child_process=self._child_siril_process,
            cancellation_check_callback=cancellation_check_callback,
            deadline_monotonic_seconds=deadline_monotonic_seconds,
            operation_timeout_seconds=operation_timeout_seconds,
        )
        self._input_pipe_descriptor = _connect_to_siril_pipe(
            input_pipe_name,
            os.O_WRONLY | binary_pipe_open_mode,
            launched_child_process=self._child_siril_process,
            cancellation_check_callback=cancellation_check_callback,
            deadline_monotonic_seconds=deadline_monotonic_seconds,
            operation_timeout_seconds=operation_timeout_seconds,
        )
        self._response_reader_thread = threading.Thread(
            target=self._read_response_lines,
            name="astrophoto-siril-pipe",
            daemon=True,
        )
        self._response_reader_thread.start()
        while True:
            siril_response_line = self._read_response_line(
                cancellation_check_callback=cancellation_check_callback,
                deadline_monotonic_seconds=deadline_monotonic_seconds,
                operation_timeout_seconds=operation_timeout_seconds,
            )
            stripped_response_text = siril_response_line.strip()
            if stripped_response_text == "ready":
                return
            if not stripped_response_text:
                continue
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
            return child_siril_process.poll() is None
        except OSError:
            return False

    def _read_response_lines(self) -> None:
        """Feed response lines from the output pipe to waiting commands."""
        output_pipe_descriptor = self._output_pipe_descriptor
        pending_response_bytes = bytearray()
        while not self._reader_stop_event.is_set():
            try:
                received_byte_chunk = os.read(output_pipe_descriptor, 65536)
            except OSError:
                break
            if not received_byte_chunk:
                break
            pending_response_bytes.extend(received_byte_chunk)
            while True:
                newline_byte_offset = pending_response_bytes.find(b"\n")
                if newline_byte_offset < 0:
                    break
                raw_response_line = bytes(
                    pending_response_bytes[:newline_byte_offset]
                )
                del pending_response_bytes[: newline_byte_offset + 1]
                if not self._is_worker_channel_active:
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
                bytes(pending_response_bytes)
                .decode("utf-8", errors="replace")
                .rstrip("\r")
            )
        self._response_line_queue.put(None)

    def _read_response_line(
        self,
        *,
        cancellation_check_callback: Callable[[], None],
        deadline_monotonic_seconds: float,
        operation_timeout_seconds: float,
    ) -> str:
        """Wait for the next response within the remaining command budget.

        Args:
            cancellation_check_callback: Callable invoked before each queue wait.
            deadline_monotonic_seconds: Monotonic deadline for the command budget.
            operation_timeout_seconds: Original timeout budget included in timeout errors.

        Returns:
            One response line emitted by Siril.

        Raises:
            RuntimeError: The process exits or closes its output pipe before responding.
            TimeoutError: The monotonic deadline elapses.
        """
        while True:
            remaining_timeout_seconds = _calculate_remaining_timeout_seconds(
                cancellation_check_callback,
                deadline_monotonic_seconds,
                operation_timeout_seconds,
            )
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
                    child_siril_process.poll()
                    if child_siril_process is not None
                    else None
                )
                if process_exit_code is not None:
                    raise RuntimeError(
                        f"Siril session exited with exit code {process_exit_code}"
                    )
                raise RuntimeError("Siril session closed its output pipe")
            return received_response_line

    def _write_siril_command(
        self,
        siril_command_line: str,
        *,
        cancellation_check_callback: Callable[[], None],
        deadline_monotonic_seconds: float,
        operation_timeout_seconds: float,
    ) -> None:
        """Send a single command line to the running Siril instance.

        Args:
            siril_command_line: Validated single-line Siril command.
            cancellation_check_callback: Callable invoked before each write attempt.
            deadline_monotonic_seconds: Monotonic deadline for the command budget.
            operation_timeout_seconds: Original timeout budget included in timeout errors.

        Raises:
            RuntimeError: The input pipe rejects a write or writes no bytes.
            TimeoutError: The monotonic deadline elapses.
        """
        encoded_command_bytes = (siril_command_line + "\n").encode("utf-8")
        written_byte_offset = 0
        while written_byte_offset < len(encoded_command_bytes):
            _calculate_remaining_timeout_seconds(
                cancellation_check_callback,
                deadline_monotonic_seconds,
                operation_timeout_seconds,
            )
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
        *,
        cancellation_check_callback: Callable[[], None],
        deadline_monotonic_seconds: float,
        operation_timeout_seconds: float,
    ) -> None:
        """Write one command and wait for its completion status.

        Args:
            siril_command_line: Validated single-line Siril command to execute.
            cancellation_check_callback: Callable polled while waiting on the pipe.
            deadline_monotonic_seconds: Monotonic deadline for the command budget.
            operation_timeout_seconds: Original timeout budget included in timeout errors.

        Raises:
            RuntimeError: Siril reports an error or unexpected completion status.
        """
        self._write_siril_command(
            siril_command_line,
            cancellation_check_callback=cancellation_check_callback,
            deadline_monotonic_seconds=deadline_monotonic_seconds,
            operation_timeout_seconds=operation_timeout_seconds,
        )
        siril_command_name = siril_command_line.split(maxsplit=1)[0]
        while True:
            siril_response_line = self._read_response_line(
                cancellation_check_callback=cancellation_check_callback,
                deadline_monotonic_seconds=deadline_monotonic_seconds,
                operation_timeout_seconds=operation_timeout_seconds,
            )
            parsed_status_fields = _parse_status_fields(siril_response_line)
            if parsed_status_fields is None:
                continue
            if parsed_status_fields == ("starting", siril_command_name):
                continue
            if parsed_status_fields == ("success", siril_command_name):
                return
            if parsed_status_fields == ("error", siril_command_name):
                raise RuntimeError("Siril command failed")
            raise RuntimeError("Siril session reported an unexpected command status")

    def run_command_batch(
        self,
        siril_command_lines: tuple[str, ...],
        *,
        cancellation_check_callback: Callable[[], None],
        deadline_monotonic_seconds: float,
        operation_timeout_seconds: float,
    ) -> None:
        """Run validated commands under a shared timeout and cancellation policy.

        Args:
            siril_command_lines: Ordered command lines to execute sequentially.
            cancellation_check_callback: Callable polled before and during each command.
            deadline_monotonic_seconds: Monotonic deadline shared by the whole batch.
            operation_timeout_seconds: Original timeout budget included in timeout errors.
        """
        cancellation_check_callback()
        for siril_command_line in siril_command_lines:
            self._run_siril_command(
                siril_command_line,
                cancellation_check_callback=cancellation_check_callback,
                deadline_monotonic_seconds=deadline_monotonic_seconds,
                operation_timeout_seconds=operation_timeout_seconds,
            )
        cancellation_check_callback()

    def close_pipe_resources(self) -> None:
        """Release the session's pipe, process, and workspace resources."""
        if self._is_session_closed:
            return
        self._is_session_closed = True
        self._reader_stop_event.set()
        child_siril_process = self._child_siril_process
        windows_process_job = self._windows_process_job
        self._windows_process_job = None
        if windows_process_job is not None:
            with suppress(OSError):
                windows_process_job.stop_assigned_processes()
            with suppress(OSError):
                windows_process_job.close_job_handle()
        if child_siril_process is not None:
            if child_siril_process.poll() is None:
                with suppress(OSError):
                    child_siril_process.kill()
            with suppress(OSError, subprocess.TimeoutExpired):
                child_siril_process.wait(timeout=_STOP_TIMEOUT_SECONDS)
        response_reader_thread = self._response_reader_thread
        if (
            response_reader_thread is not None
            and response_reader_thread is not threading.current_thread()
        ):
            response_reader_thread.join(timeout=_READER_JOIN_SECONDS)
        for descriptor_attribute_name in (
            "_input_pipe_descriptor",
            "_output_pipe_descriptor",
        ):
            pipe_descriptor_value = getattr(
                self, descriptor_attribute_name
            )
            if pipe_descriptor_value >= 0:
                setattr(self, descriptor_attribute_name, -1)
                with suppress(OSError):
                    os.close(pipe_descriptor_value)
        self._response_line_queue.put(None)
        remove_workspace_directory(self.workspace_directory_path)


def _acquire_session_access_lock(
    *,
    cancellation_check_callback: Callable[[], None],
    deadline_monotonic_seconds: float,
    operation_timeout_seconds: float,
) -> None:
    """Acquire exclusive session access within the caller's time budget.

    Args:
        cancellation_check_callback: Callable invoked before each lock wait attempt.
        deadline_monotonic_seconds: Monotonic deadline for acquiring access.
        operation_timeout_seconds: Original timeout budget included in timeout errors.

    Raises:
        TimeoutError: The monotonic deadline elapses before the lock is acquired.
    """
    while True:
        remaining_timeout_seconds = _calculate_remaining_timeout_seconds(
            cancellation_check_callback,
            deadline_monotonic_seconds,
            operation_timeout_seconds,
        )
        if _session_access_lock.acquire(
            timeout=min(
                _POLL_INTERVAL_SECONDS, remaining_timeout_seconds
            )
        ):
            return


def run_siril_commands(
    executable_filesystem_path: Path,
    siril_command_lines: tuple[str, ...],
    *,
    cancellation_check_callback: Callable[[], None],
    operation_timeout_seconds: float,
) -> None:
    """Run one sequential command batch in the shared Siril pipe session.

    Args:
        executable_filesystem_path: Local Siril CLI executable used for the batch.
        siril_command_lines: Ordered single-line commands to execute.
        cancellation_check_callback: Callable polled for cancellation across the batch.
        operation_timeout_seconds: Positive finite timeout budget in seconds.

    Raises:
        ValueError: The timeout or command lines are invalid.
        RuntimeError: Siril startup or command execution fails.
        TimeoutError: The shared timeout budget elapses.
    """
    operation_timeout_seconds = _validate_finite_timeout_seconds(
        operation_timeout_seconds
    )
    _validate_siril_command_lines(siril_command_lines)
    deadline_monotonic_seconds = time.monotonic() + operation_timeout_seconds
    _acquire_session_access_lock(
        cancellation_check_callback=cancellation_check_callback,
        deadline_monotonic_seconds=deadline_monotonic_seconds,
        operation_timeout_seconds=operation_timeout_seconds,
    )
    try:
        _calculate_remaining_timeout_seconds(
            cancellation_check_callback,
            deadline_monotonic_seconds,
            operation_timeout_seconds,
        )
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
                    tempfile.mkdtemp(prefix=_SESSION_DIR_PREFIX)
                )
                active_pipe_session = _SirilCommandPipeSession(
                    resolved_executable_path,
                    executable_file_identity,
                    workspace_directory_path,
                )
                _SHARED_PIPE_SESSION_SLOTS[0] = active_pipe_session
                active_pipe_session.start_siril_process(
                    cancellation_check_callback=cancellation_check_callback,
                    deadline_monotonic_seconds=deadline_monotonic_seconds,
                    operation_timeout_seconds=operation_timeout_seconds,
                )
            active_pipe_session.run_command_batch(
                siril_command_lines,
                cancellation_check_callback=cancellation_check_callback,
                deadline_monotonic_seconds=deadline_monotonic_seconds,
                operation_timeout_seconds=operation_timeout_seconds,
            )
        except BaseException:
            _SHARED_PIPE_SESSION_SLOTS[0] = None
            if active_pipe_session is not None:
                active_pipe_session.close_pipe_resources()
            raise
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
