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

from .workspace import remove_workspace

_SESSION_DIR_PREFIX = "siril-session-"
_POLL_INTERVAL_SECONDS = 0.05
_STOP_TIMEOUT_SECONDS = 5.0
_READER_JOIN_SECONDS = 0.1
_CONFIG = b"[core]\nforce_16bit=false\n"
_CREATION_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
_STATUS_LINE = re.compile(r"status\s*:\s*(.*)")
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9

_lock = threading.Lock()
_session: _PipeSession | None = None


class _JobBasicLimitInformation(ctypes.Structure):
    """Describe basic Windows process job limits for ctypes."""

    _fields_ = [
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


class _IoCounters(ctypes.Structure):
    """Mirror the Windows job I/O counters required by the limits structure."""

    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class _JobExtendedLimitInformation(ctypes.Structure):
    """Pass process lifetime limits through the Windows job API."""

    _fields_ = [
        ("BasicLimitInformation", _JobBasicLimitInformation),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _WindowsJob:
    """Keep child processes scoped to the lifetime of an owned job."""

    def __init__(self) -> None:
        """Prepare the Windows job handle for a new process group."""
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._create = self._kernel32.CreateJobObjectW
        self._create.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        self._create.restype = wintypes.HANDLE
        self._set = self._kernel32.SetInformationJobObject
        self._set.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        self._set.restype = wintypes.BOOL
        self._assign = self._kernel32.AssignProcessToJobObject
        self._assign.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self._assign.restype = wintypes.BOOL
        self._terminate = self._kernel32.TerminateJobObject
        self._terminate.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self._terminate.restype = wintypes.BOOL
        self._close = self._kernel32.CloseHandle
        self._close.argtypes = [wintypes.HANDLE]
        self._close.restype = wintypes.BOOL
        handle = self._create(None, None)
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self._handle = handle
        try:
            info = _JobExtendedLimitInformation()
            info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not self._set(
                self._handle,
                _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                ctypes.byref(info),
                ctypes.sizeof(info),
            ):
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            self.close()
            raise

    def assign(self, process: subprocess.Popen[bytes]) -> None:
        """Add the launched process to the job."""
        if not self._assign(self._handle, process._handle):
            raise ctypes.WinError(ctypes.get_last_error())

    def terminate(self) -> None:
        """Stop the processes assigned to this job."""
        if self._handle and not self._terminate(self._handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self) -> None:
        """Release the native job handle."""
        handle = getattr(self, "_handle", None)
        self._handle = None
        if handle and not self._close(handle):
            raise ctypes.WinError(ctypes.get_last_error())


def _bind_job(process: subprocess.Popen[bytes]) -> _WindowsJob | None:
    """Bind the child process to the job on supported systems."""
    if os.name != "nt":
        return None
    job: _WindowsJob | None = None
    try:
        job = _WindowsJob()
        job.assign(process)
        return job
    except (AttributeError, OSError):
        if job is not None:
            with suppress(OSError):
                job.close()
    return None


def isolated_environment(workdir: Path) -> dict[str, str]:
    """Build the isolated environment used by each Siril process."""
    env = os.environ.copy()
    # Siril starts its own Python runtime asynchronously. Keep its installed
    # runtime in place. Only the per-run settings and work files are transient.
    for key in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "TEMP", "TMP"):
        env[key] = str(workdir)
    if os.name == "nt":
        env["XDG_DATA_HOME"] = env["LOCALAPPDATA"]
    return env


def _finite_timeout(timeout: float) -> float:
    """Reject invalid execution budgets before starting a command."""
    value = float(timeout)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError("timeout must be positive and finite")
    return value


def _validate_commands(commands: tuple[str, ...]) -> None:
    """Validate command boundaries before writing to the pipe."""
    if not commands:
        raise ValueError("commands must not be empty")
    for command in commands:
        if not command or any(character in command for character in "\0\r\n"):
            raise ValueError("commands must be single non-empty lines without line breaks")


def _timeout_error(timeout: float) -> TimeoutError:
    """Build the execution timeout reported to the caller."""
    return TimeoutError(f"Siril session exceeded {timeout:g} seconds")


def _status_fields(line: str) -> tuple[str, ...] | None:
    """Extract status fields from a Siril response."""
    match = _STATUS_LINE.fullmatch(line.strip())
    if match is None:
        return None
    return tuple(match.group(1).split())


def _wait_remaining(
    cancel: Callable[[], None],
    deadline: float,
    timeout: float,
) -> float:
    """Calculate the wait interval remaining before the deadline."""
    cancel()
    remaining = deadline - time.monotonic()
    if remaining <= 0.0:
        raise _timeout_error(timeout)
    return remaining


def _executable_state(executable: Path) -> tuple[Path, tuple[int, int, int, int]]:
    """Capture file identity for deciding whether to reuse a session."""
    if not executable.is_absolute():
        raise ValueError("executable must be an absolute path")
    resolved = executable.resolve(strict=True)
    info = resolved.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("executable must be a regular file")
    return resolved, (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def _connect_pipe(
    path: str,
    flags: int,
    *,
    process: subprocess.Popen[bytes],
    cancel: Callable[[], None],
    deadline: float,
    timeout: float,
) -> int:
    """Connect to the command channel of the launched process."""
    while True:
        remaining = _wait_remaining(cancel, deadline, timeout)
        try:
            return os.open(path, flags)
        except OSError as exc:
            returncode = process.poll()
            if returncode is not None:
                raise RuntimeError(f"Siril session exited with exit code {returncode}") from exc
            time.sleep(min(_POLL_INTERVAL_SECONDS, remaining))


class _PipeSession:
    """Own one Siril command pipe and its process until shutdown."""

    def __init__(
        self,
        executable: Path,
        identity: tuple[int, int, int, int],
        workdir: Path,
    ) -> None:
        """Initialize process and pipe state for one executable."""
        self.executable = executable
        self.identity = identity
        self.workdir = workdir
        self._process: subprocess.Popen[bytes] | None = None
        self._job: _WindowsJob | None = None
        self._in_fd = -1
        self._out_fd = -1
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._worker_active = False
        self._reader_thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._closed = False
        self.worker_key: bytes | None = None

    def start(
        self,
        *,
        cancel: Callable[[], None],
        deadline: float,
        timeout: float,
    ) -> None:
        """Start an owned Siril process and connect its command channel."""
        config = self.workdir / "siril.ini"
        config.write_bytes(_CONFIG)
        suffix = f"astrophoto-{uuid.uuid4().hex}"
        in_name = rf"\\.\pipe\{suffix}-in"
        out_name = rf"\\.\pipe\{suffix}-out"
        env = isolated_environment(self.workdir)
        if self.worker_key:
            env["ASTROPHOTO_WORKER_KEY"] = self.worker_key.hex()
            env.pop("PYTHONPATH", None)
        self._process = subprocess.Popen(
            [
                str(self.executable),
                "--initfile",
                str(config),
                "--offline",
                "--pipe",
                "--inpipe",
                in_name,
                "--outpipe",
                out_name,
            ],
            cwd=self.workdir,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            shell=False,
            creationflags=_CREATION_FLAGS,
        )
        self._job = _bind_job(self._process)
        binary = getattr(os, "O_BINARY", 0)
        self._out_fd = _connect_pipe(
            out_name,
            os.O_RDONLY | binary,
            process=self._process,
            cancel=cancel,
            deadline=deadline,
            timeout=timeout,
        )
        self._in_fd = _connect_pipe(
            in_name,
            os.O_WRONLY | binary,
            process=self._process,
            cancel=cancel,
            deadline=deadline,
            timeout=timeout,
        )
        self._reader_thread = threading.Thread(
            target=self._reader,
            name="astrophoto-siril-pipe",
            daemon=True,
        )
        self._reader_thread.start()
        while True:
            line = self._read_line(cancel=cancel, deadline=deadline, timeout=timeout)
            text = line.strip()
            if text == "ready":
                return
            if not text:
                continue
            status = _status_fields(text)
            if status is None:
                continue
            if status and status[0] == "error":
                raise RuntimeError("Siril session reported an error before ready")
            raise RuntimeError("Siril session reported an unexpected status before ready")

    def matches(self, executable: Path, identity: tuple[int, int, int, int]) -> bool:
        """Check that a cached session still corresponds to the requested executable."""
        return self.executable == executable and self.identity == identity

    def is_alive(self) -> bool:
        """Report whether the process is still running."""
        process = self._process
        if process is None:
            return False
        try:
            return process.poll() is None
        except OSError:
            return False

    def _reader(self) -> None:
        """Feed responses from the pipe to the waiting command."""
        fd = self._out_fd
        pending = bytearray()
        while not self._stop.is_set():
            try:
                chunk = os.read(fd, 65536)
            except OSError:
                break
            if not chunk:
                break
            pending.extend(chunk)
            while True:
                newline = pending.find(b"\n")
                if newline < 0:
                    break
                raw = bytes(pending[:newline])
                del pending[: newline + 1]
                if not self._worker_active:
                    self._lines.put(raw.decode("utf-8", errors="replace").rstrip("\r"))
        if pending and not self._stop.is_set():
            self._lines.put(bytes(pending).decode("utf-8", errors="replace").rstrip("\r"))
        self._lines.put(None)

    def _read_line(
        self,
        *,
        cancel: Callable[[], None],
        deadline: float,
        timeout: float,
    ) -> str:
        """Wait for the next response within the remaining command budget."""
        while True:
            remaining = _wait_remaining(cancel, deadline, timeout)
            try:
                line = self._lines.get(timeout=min(_POLL_INTERVAL_SECONDS, remaining))
            except queue.Empty:
                continue
            if line is None:
                process = self._process
                returncode = process.poll() if process is not None else None
                if returncode is not None:
                    raise RuntimeError(f"Siril session exited with exit code {returncode}")
                raise RuntimeError("Siril session closed its output pipe")
            return line

    def _write_command(
        self,
        command: str,
        *,
        cancel: Callable[[], None],
        deadline: float,
        timeout: float,
    ) -> None:
        """Send a single command to the running Siril instance."""
        payload = (command + "\n").encode("utf-8")
        offset = 0
        while offset < len(payload):
            _wait_remaining(cancel, deadline, timeout)
            try:
                written = os.write(self._in_fd, payload[offset:])
            except OSError as exc:
                raise RuntimeError("Siril session input pipe write failed") from exc
            if written <= 0:
                raise RuntimeError("Siril session input pipe wrote no data")
            offset += written

    def _run_command(
        self,
        command: str,
        *,
        cancel: Callable[[], None],
        deadline: float,
        timeout: float,
    ) -> None:
        """Write one command and wait for its completion status."""
        self._write_command(command, cancel=cancel, deadline=deadline, timeout=timeout)
        command_name = command.split(maxsplit=1)[0]
        while True:
            line = self._read_line(cancel=cancel, deadline=deadline, timeout=timeout)
            status = _status_fields(line)
            if status is None:
                continue
            if status == ("starting", command_name):
                continue
            if status == ("success", command_name):
                return
            if status == ("error", command_name):
                raise RuntimeError("Siril command failed")
            raise RuntimeError("Siril session reported an unexpected command status")

    def run(
        self,
        commands: tuple[str, ...],
        *,
        cancel: Callable[[], None],
        deadline: float,
        timeout: float,
    ) -> None:
        """Run the validated commands under a shared timeout and cancellation policy."""
        cancel()
        for command in commands:
            self._run_command(command, cancel=cancel, deadline=deadline, timeout=timeout)
        cancel()

    def close(self) -> None:
        """Release the session's pipe and process resources."""
        if self._closed:
            return
        self._closed = True
        self._stop.set()
        process = self._process
        job = self._job
        self._job = None
        if job is not None:
            with suppress(OSError):
                job.terminate()
            with suppress(OSError):
                job.close()
        if process is not None:
            if process.poll() is None:
                with suppress(OSError):
                    process.kill()
            with suppress(OSError, subprocess.TimeoutExpired):
                process.wait(timeout=_STOP_TIMEOUT_SECONDS)
        thread = self._reader_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=_READER_JOIN_SECONDS)
        for attribute in ("_in_fd", "_out_fd"):
            descriptor = getattr(self, attribute)
            if descriptor >= 0:
                setattr(self, attribute, -1)
                with suppress(OSError):
                    os.close(descriptor)
        self._lines.put(None)
        remove_workspace(self.workdir)


def _acquire_lock(
    *,
    cancel: Callable[[], None],
    deadline: float,
    timeout: float,
) -> None:
    """Acquire exclusive session access within the caller's time budget."""
    while True:
        remaining = _wait_remaining(cancel, deadline, timeout)
        if _lock.acquire(timeout=min(_POLL_INTERVAL_SECONDS, remaining)):
            return


def run(
    executable: Path,
    commands: tuple[str, ...],
    *,
    cancel: Callable[[], None],
    timeout: float,
) -> None:
    """Run one sequential command batch in the shared Siril pipe session."""
    global _session
    timeout = _finite_timeout(timeout)
    _validate_commands(commands)
    deadline = time.monotonic() + timeout
    _acquire_lock(cancel=cancel, deadline=deadline, timeout=timeout)
    try:
        _wait_remaining(cancel, deadline, timeout)
        resolved, identity = _executable_state(executable)
        current = _session
        if current is not None and (not current.matches(resolved, identity) or not current.is_alive()):
            _session = None
            current.close()
            current = None
        try:
            if current is None:
                workdir = Path(tempfile.mkdtemp(prefix=_SESSION_DIR_PREFIX))
                current = _PipeSession(resolved, identity, workdir)
                _session = current
                current.start(cancel=cancel, deadline=deadline, timeout=timeout)
            current.run(commands, cancel=cancel, deadline=deadline, timeout=timeout)
        except BaseException:
            _session = None
            if current is not None:
                current.close()
            raise
    finally:
        _lock.release()


def shutdown() -> None:
    """Stop the shared Siril session and release its isolated directory."""
    global _session
    with _lock:
        current = _session
        _session = None
        if current is not None:
            current.close()


atexit.register(shutdown)
