"""Run a CLI in an isolated process tree and reap it on interruption."""

import json
import logging
import os
import signal
import subprocess
import sys
import time


logger = logging.getLogger(__name__)


class _WindowsJob:
    """A job is assigned to a gated launcher before it can spawn the CLI."""

    def __init__(self, *, kill_on_close=False):
        import ctypes
        from ctypes import wintypes

        self.ctypes = ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        kernel.AssignProcessToJobObject.restype = wintypes.BOOL
        kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        kernel.TerminateJobObject.restype = wintypes.BOOL
        kernel.QueryInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID,
                                                     wintypes.DWORD, wintypes.LPVOID)
        kernel.QueryInformationJobObject.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel.CloseHandle.restype = wintypes.BOOL
        self.kernel = kernel
        self.handle = kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        if kill_on_close:
            try:
                self._enable_kill_on_close()
            except BaseException:
                self.close()
                raise

    def _enable_kill_on_close(self):
        from ctypes import wintypes

        c = self.ctypes

        class BasicLimits(c.Structure):
            _fields_ = [("process_time", c.c_int64), ("job_time", c.c_int64), ("flags", wintypes.DWORD),
                        ("min_working_set", c.c_size_t), ("max_working_set", c.c_size_t),
                        ("active_process_limit", wintypes.DWORD), ("affinity", c.c_size_t),
                        ("priority_class", wintypes.DWORD), ("scheduling_class", wintypes.DWORD)]

        class ExtendedLimits(c.Structure):
            _fields_ = [("basic", BasicLimits), ("io_counters", c.c_uint64 * 6),
                        ("process_memory", c.c_size_t), ("job_memory", c.c_size_t),
                        ("peak_process_memory", c.c_size_t), ("peak_job_memory", c.c_size_t)]

        job_object_extended_limit_information = 9
        job_object_limit_kill_on_job_close = 0x2000
        limits = ExtendedLimits()
        limits.basic.flags = job_object_limit_kill_on_job_close
        setter = self.kernel.SetInformationJobObject
        setter.argtypes = (wintypes.HANDLE, c.c_int, wintypes.LPVOID, wintypes.DWORD)
        setter.restype = wintypes.BOOL
        if not setter(self.handle, job_object_extended_limit_information, c.byref(limits), c.sizeof(limits)):
            raise c.WinError(c.get_last_error())

    def assign(self, process):
        if not self.kernel.AssignProcessToJobObject(self.handle, process._handle):
            raise self.ctypes.WinError(self.ctypes.get_last_error())

    def active(self):
        c = self.ctypes

        class Accounting(c.Structure):
            _fields_ = [("total_user", c.c_longlong), ("total_kernel", c.c_longlong),
                        ("period_user", c.c_longlong), ("period_kernel", c.c_longlong),
                        ("faults", c.c_uint32), ("total", c.c_uint32),
                        ("active", c.c_uint32), ("terminated", c.c_uint32)]

        data = Accounting()
        if not self.kernel.QueryInformationJobObject(self.handle, 1, c.byref(data), c.sizeof(data), None):
            raise c.WinError(c.get_last_error())
        return data.active

    def terminate(self):
        if not self.kernel.TerminateJobObject(self.handle, 1):
            raise self.ctypes.WinError(self.ctypes.get_last_error())

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


# The launcher reads a one-byte gate before starting the target. It cannot
# create a descendant before assignment to its job succeeds.
_WINDOWS_GATE = (
    "import json,subprocess,sys; "
    "gate=sys.stdin.buffer.read(1); "
    "sys.exit(subprocess.call(json.loads(sys.argv[1]),stdin=subprocess.DEVNULL) if gate==b'1' else 125)"
)


def _group_exists(group):
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    return True


def run_process_tree(argv, *, cwd, env, log, checkpoint, timeout=None, post_exit_timeout=30.0, kill_on_close=False):
    """Run argv without a shell, waiting for descendants on success and failure.

    Raises TimeoutError on deadline or undrained descendants. On interruption,
    the original exception propagates only after termination has been attempted.
    A Windows job with kill_on_close also terminates its processes if the owner exits.
    A POSIX child that deliberately creates a new session can escape the group.
    """
    deadline = None if timeout is None else time.monotonic() + timeout
    job = None
    process = None
    assigned = False
    try:
        checkpoint()
        if os.name == "nt":
            job = _WindowsJob(kill_on_close=kill_on_close)
            process = subprocess.Popen([sys.executable, "-c", _WINDOWS_GATE, json.dumps(list(map(str, argv)))],
                cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            job.assign(process)
            assigned = True
            process.stdin.write(b"1")
            process.stdin.close()
        else:
            process = subprocess.Popen(list(map(str, argv)), cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                       stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        while process.poll() is None:
            checkpoint()
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("CLI execution timed out")
            time.sleep(0.05)
        returncode = process.wait()
        # Siril can spawn a Python initialization process which outlives the
        # CLI and holds its working directory. Do not clean up or publish yet.
        drain_deadline = time.monotonic() + post_exit_timeout
        while job.active() if job is not None else _group_exists(process.pid):
            checkpoint()
            if (deadline is not None and time.monotonic() >= deadline) or time.monotonic() >= drain_deadline:
                raise TimeoutError("CLI descendants did not exit after the CLI")
            time.sleep(0.05)
        checkpoint()
        return returncode
    except BaseException:
        try:
            if process is not None:
                if job is not None and assigned:
                    job.terminate()
                    process.wait(timeout=10)
                    end = time.monotonic() + 10
                    while job.active():
                        if time.monotonic() >= end:
                            raise RuntimeError("Failed to terminate CLI descendants")
                        time.sleep(0.05)
                elif job is not None:
                    if process.poll() is None:
                        process.kill()
                    process.wait(timeout=10)
                else:
                    try:
                        os.killpg(process.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    end = time.monotonic() + 1
                    while _group_exists(process.pid) and time.monotonic() < end:
                        process.poll()
                        time.sleep(0.05)
                    if _group_exists(process.pid):
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    process.wait(timeout=10)
                    end = time.monotonic() + 10
                    while _group_exists(process.pid):
                        if time.monotonic() >= end:
                            raise RuntimeError("Failed to terminate CLI process group")
                        time.sleep(0.05)
        except (OSError, RuntimeError, subprocess.SubprocessError):
            logger.exception("Could not terminate or reap the Siril process tree")
        raise
    finally:
        if job is not None:
            job.close()
