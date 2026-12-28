"""Use creation-time nested Windows jobs to isolate only AstroPhoto-owned children."""

from __future__ import annotations

import ctypes
import os
import subprocess
import threading
import time
from collections.abc import Callable
from contextlib import ExitStack
from ctypes import wintypes
from dataclasses import dataclass
from typing import BinaryIO

import psutil

from ...nodes.processes import ManagedProcessOptions

_JOB_BASIC_ACCOUNTING = 1
_JOB_PROCESS_ID_LIST = 3
_JOB_EXTENDED_LIMITS = 9
_JOB_CPU_CONTROL = 15
_JOB_MEMORY_LIMIT_MASK = 0x200
_JOB_KILL_ON_CLOSE_MASK = 0x2000
_JOB_CPU_HARD_LIMIT_FLAGS = 0x5
_PROCESS_JOB_ATTRIBUTE = 0x2000D
_PROCESS_HANDLE_ATTRIBUTE = 0x20002
_EXTENDED_STARTUP_INFO_MASK = 0x80000
_UNICODE_ENVIRONMENT_MASK = 0x400
_STARTUP_STANDARD_HANDLES_MASK = 0x100
_STARTUP_SHOW_WINDOW_MASK = 1
_WAIT_EXPIRED_CODE = 258
_INFINITE_WAIT_MS = 0xFFFFFFFF
_MORE_DATA_CODE = 234
_WINDOWS_TICKS_PER_SECOND = 10_000_000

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


class _WindowsStartupLayout(ctypes.Structure):
    """Mirror STARTUPINFOEXW, including its extended attribute list."""


_WindowsStartupLayout._fields_ = [
    ("cb",wintypes.DWORD),("lpReserved",wintypes.LPWSTR),("lpDesktop",wintypes.LPWSTR),("lpTitle",wintypes.LPWSTR),
    ("dwX",wintypes.DWORD),("dwY",wintypes.DWORD),("dwXSize",wintypes.DWORD),("dwYSize",wintypes.DWORD),
    ("dwXCountChars",wintypes.DWORD),("dwYCountChars",wintypes.DWORD),("dwFillAttribute",wintypes.DWORD),
    ("dwFlags",wintypes.DWORD),("wShowWindow",wintypes.WORD),("cbReserved2",wintypes.WORD),("lpReserved2",wintypes.LPVOID),
    ("hStdInput",wintypes.HANDLE),("hStdOutput",wintypes.HANDLE),("hStdError",wintypes.HANDLE),("lpAttributeList",wintypes.LPVOID),
]


class _WindowsProcessLayout(ctypes.Structure):
    """Hold raw CreateProcessW results until the launcher confirms membership."""


_WindowsProcessLayout._fields_ = [
    ("hProcess",wintypes.HANDLE),("hThread",wintypes.HANDLE),("dwProcessId",wintypes.DWORD),("dwThreadId",wintypes.DWORD),
]


class _WindowsMemoryLayout(ctypes.Structure):
    """Return current physical and commit headroom from GlobalMemoryStatusEx."""


_WindowsMemoryLayout._fields_ = [
    ("dwLength",wintypes.DWORD),("dwMemoryLoad",wintypes.DWORD),
    ("ullTotalPhys",ctypes.c_uint64),("ullAvailPhys",ctypes.c_uint64),("ullTotalPageFile",ctypes.c_uint64),
    ("ullAvailPageFile",ctypes.c_uint64),("ullTotalVirtual",ctypes.c_uint64),("ullAvailVirtual",ctypes.c_uint64),
    ("ullAvailExtendedVirtual",ctypes.c_uint64),
]


def _load_windows_library():
    """Set native handle widths before any process or job call."""
    windows_kernel_library = ctypes.WinDLL("kernel32",use_last_error=True)
    process_handle_type = wintypes.HANDLE
    native_pointer_type = wintypes.LPVOID
    native_integer_type = wintypes.DWORD
    windows_kernel_library.CreateJobObjectW.restype = process_handle_type
    windows_kernel_library.CreateJobObjectW.argtypes = [native_pointer_type,wintypes.LPCWSTR]
    windows_kernel_library.SetInformationJobObject.argtypes = [process_handle_type,ctypes.c_int,native_pointer_type,native_integer_type]
    windows_kernel_library.QueryInformationJobObject.argtypes = [process_handle_type,ctypes.c_int,native_pointer_type,native_integer_type,native_pointer_type]
    windows_kernel_library.CloseHandle.argtypes=[process_handle_type]
    windows_kernel_library.IsProcessInJob.argtypes=[process_handle_type,process_handle_type,native_pointer_type]
    windows_kernel_library.TerminateJobObject.argtypes=[process_handle_type,native_integer_type]
    windows_kernel_library.GetExitCodeProcess.argtypes=[process_handle_type,native_pointer_type]
    windows_kernel_library.WaitForSingleObject.argtypes=[process_handle_type,native_integer_type]
    windows_kernel_library.WaitForSingleObject.restype=native_integer_type
    windows_kernel_library.InitializeProcThreadAttributeList.argtypes=[native_pointer_type,native_integer_type,native_integer_type,native_pointer_type]
    windows_kernel_library.DeleteProcThreadAttributeList.argtypes=[native_pointer_type]
    windows_kernel_library.DeleteProcThreadAttributeList.restype=None
    windows_kernel_library.UpdateProcThreadAttribute.argtypes=[
        native_pointer_type,native_integer_type,ctypes.c_size_t,native_pointer_type,ctypes.c_size_t,native_pointer_type,native_pointer_type,
    ]
    windows_kernel_library.CreateProcessW.argtypes=[
        wintypes.LPCWSTR,wintypes.LPWSTR,native_pointer_type,native_pointer_type,wintypes.BOOL,native_integer_type,
        native_pointer_type,wintypes.LPCWSTR,native_pointer_type,native_pointer_type,
    ]
    return windows_kernel_library


def _check_windows_call(native_call_result: int) -> None:
    """Raise the last Windows error without exposing the command or environment.

    Args:
        native_call_result: Win32 success value or a valid non-null handle.
    """
    if not native_call_result:
        raise ctypes.WinError(ctypes.get_last_error())


def read_system_capacity() -> tuple[int,int]:
    """Read physical availability and commit headroom independently."""
    system_memory_status = _WindowsMemoryLayout()
    system_memory_status.dwLength = ctypes.sizeof(system_memory_status)
    _check_windows_call(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(system_memory_status)))
    return system_memory_status.ullAvailPhys,system_memory_status.ullAvailPageFile


@dataclass(frozen=True,slots=True)
class ProcessUsageSnapshot:
    """Track current private commit by child scope and cumulative CPU of the parent."""

    private_bytes_by_generation: dict[int,int]
    group_cpu_seconds: float


class WindowsProcessSession:
    """Retain an explicit process and its dedicated group until the owner closes both."""

    def __init__(self, windows_kernel_library, process_information_record: _WindowsProcessLayout, child_group_handle: int,
                 process_input_stream: BinaryIO | None, process_output_stream: BinaryIO | None,
                 session_release_callback: Callable[[],None],process_execution_generation: int) -> None:
        """Adopt a verified process group and the two parent pipe ends.

        Args:
            windows_kernel_library: Typed Win32 functions.
            process_information_record: Identity returned by CreateProcessW.
            child_group_handle: Dedicated group, never the shared application group.
            process_input_stream: Parent writer, when required.
            process_output_stream: Parent reader, when required.
            session_release_callback: Unregister and release the job once.
            process_execution_generation: Runtime generation for attribution across reuse.
        """
        self._windows_kernel_library = windows_kernel_library
        self._child_process_handle = process_information_record.hProcess
        self._child_group_handle = child_group_handle
        self.managed_process_id = process_information_record.dwProcessId
        self.process_execution_generation = process_execution_generation
        self.process_input_stream = process_input_stream
        self.process_output_stream = process_output_stream
        self._session_release_callback = session_release_callback
        self._process_exit_code: int | None = None
        self._process_close_lock = threading.Lock()

    def read_exit_status(self) -> int | None:
        """Poll the process handle, unaffected by a PID being reused."""
        if self._process_exit_code is not None:
            return self._process_exit_code
        try:
            return self.wait_for_exit(0)
        except subprocess.TimeoutExpired:
            return None

    def wait_for_exit(self, exit_timeout_seconds: float | None = None) -> int:
        """Wait only for this child, retaining a terminal result after handle closure.

        Args:
            exit_timeout_seconds: Maximum wait in seconds, or no deadline.
        """
        if self._process_exit_code is not None:
            return self._process_exit_code
        maximum_wait_ms = _INFINITE_WAIT_MS if exit_timeout_seconds is None else min(_INFINITE_WAIT_MS-1,max(0,int(exit_timeout_seconds*1000)))
        process_wait_result = self._windows_kernel_library.WaitForSingleObject(self._child_process_handle,maximum_wait_ms)
        if process_wait_result == _WAIT_EXPIRED_CODE:
            raise subprocess.TimeoutExpired("managed process",exit_timeout_seconds)
        if process_wait_result != 0:
            raise ctypes.WinError(ctypes.get_last_error())
        process_exit_code = wintypes.DWORD()
        _check_windows_call(self._windows_kernel_library.GetExitCodeProcess(self._child_process_handle,ctypes.byref(process_exit_code)))
        self._process_exit_code = process_exit_code.value
        return self._process_exit_code

    def stop_process_tree(self) -> None:
        """Stop the dedicated group without touching the shared parent job."""
        with self._process_close_lock:
            if self._child_group_handle:
                _check_windows_call(self._windows_kernel_library.TerminateJobObject(self._child_group_handle,1))

    def close_process_session(self) -> None:
        """Close pipes and release the dedicated group only after the process exits."""
        with self._process_close_lock:
            if not self._child_group_handle:
                return
            self.wait_for_exit(0)
            for process_pipe_stream in (self.process_input_stream,self.process_output_stream):
                if process_pipe_stream:
                    process_pipe_stream.close()
            self._session_release_callback()
            self._child_group_handle = None
            self._windows_kernel_library.CloseHandle(self._child_process_handle)

class WindowsJobController:
    """Set aggregate hard limits and attach each process to two jobs at creation."""

    def __init__(self) -> None:
        """Keep the ComfyUI host and unrelated programs outside the managed tree."""
        self._windows_kernel_library = _load_windows_library()
        self._group_state_lock = threading.RLock()
        self._child_groups_by_generation: dict[int,int]={}
        self.process_exit_callback = None
        self._parent_group_handle = self._windows_kernel_library.CreateJobObjectW(None,None)
        _check_windows_call(self._parent_group_handle)

    def _set_group_limits(self,process_group_handle: int, information_class_code: int, group_limit_layout) -> None:
        """Commit one native job configuration.

        Args:
            process_group_handle: Owned job.
            information_class_code: Job information selector.
            group_limit_layout: Native layout with the requested flags.
        """
        _check_windows_call(self._windows_kernel_library.SetInformationJobObject(
            process_group_handle,information_class_code,ctypes.byref(group_limit_layout),ctypes.sizeof(group_limit_layout)
        ))

    def _read_group_statistics(self,process_group_handle: int,information_class_code: int,group_info_layout) -> None:
        """Read effective job settings or current accounting.

        Args:
            process_group_handle: Job with query permission.
            information_class_code: Windows job information selector.
            group_info_layout: Destination of the native query.
        """
        _check_windows_call(self._windows_kernel_library.QueryInformationJobObject(
            process_group_handle,information_class_code,ctypes.byref(group_info_layout),ctypes.sizeof(group_info_layout),None
        ))

    def apply_resource_limits(self,managed_memory_limit_bytes: int,managed_cpu_limit_percent: int) -> tuple[bool,bool]:
        """Apply and read back the independent aggregate commit and CPU hard limits.

        Args:
            managed_memory_limit_bytes: Total allowed job commitment.
            managed_cpu_limit_percent: Aggregate CPU rate from one to one hundred.
        """
        with self._group_state_lock:
            is_memory_limit_applied = False
            is_cpu_limit_applied = False
            try:
                memory_limit_layout = _WindowsJobExtendedLimitLayout()
                memory_limit_layout.BasicLimitInformation.LimitFlags = _JOB_MEMORY_LIMIT_MASK
                memory_limit_layout.JobMemoryLimit = managed_memory_limit_bytes
                self._set_group_limits(self._parent_group_handle,_JOB_EXTENDED_LIMITS,memory_limit_layout)
                self._read_group_statistics(self._parent_group_handle,_JOB_EXTENDED_LIMITS,memory_limit_layout)
                is_memory_limit_applied = bool(memory_limit_layout.BasicLimitInformation.LimitFlags & _JOB_MEMORY_LIMIT_MASK) and memory_limit_layout.JobMemoryLimit==managed_memory_limit_bytes
            except OSError:
                pass
            try:
                cpu_limit_layout = (wintypes.DWORD*2)(_JOB_CPU_HARD_LIMIT_FLAGS,managed_cpu_limit_percent*100)
                self._set_group_limits(self._parent_group_handle,_JOB_CPU_CONTROL,cpu_limit_layout)
                self._read_group_statistics(self._parent_group_handle,_JOB_CPU_CONTROL,cpu_limit_layout)
                is_cpu_limit_applied = tuple(cpu_limit_layout)==(_JOB_CPU_HARD_LIMIT_FLAGS,managed_cpu_limit_percent*100)
            except OSError:
                pass
            return is_memory_limit_applied,is_cpu_limit_applied

    def _list_group_processes(self,process_group_handle: int) -> set[int]:
        """Query actual group members including venv launchers and their interpreters.

        Args:
            process_group_handle: Parent or owned subgroup.
        """
        member_buffer_count=16
        while True:
            process_list_buffer=ctypes.create_string_buffer(8+member_buffer_count*ctypes.sizeof(ctypes.c_size_t))
            try:
                self._read_group_statistics(process_group_handle,_JOB_PROCESS_ID_LIST,process_list_buffer)
                member_process_count=wintypes.DWORD.from_buffer(process_list_buffer,4).value
                return set((ctypes.c_size_t*member_process_count).from_buffer(process_list_buffer,8))
            except OSError as process_list_error:
                if process_list_error.winerror!=_MORE_DATA_CODE:
                    raise
                member_buffer_count*=2

    def read_process_usage(self) -> ProcessUsageSnapshot:
        """Account by verified membership, never by executable name or historical peak."""
        with self._group_state_lock:
            parent_process_ids=self._list_group_processes(self._parent_group_handle)
            child_members_by_generation={process_execution_generation:self._list_group_processes(child_group_handle)
                                         for process_execution_generation,child_group_handle in self._child_groups_by_generation.items()}
            cpu_time_layout=(ctypes.c_int64*6)()
            self._read_group_statistics(self._parent_group_handle,_JOB_BASIC_ACCOUNTING,cpu_time_layout)
        private_bytes_by_generation={}
        counted_process_ids=set()
        for process_execution_generation,child_process_ids in [*child_members_by_generation.items(),(0,parent_process_ids)]:
            process_usage_bytes=0
            for child_process_id in child_process_ids-counted_process_ids:
                try:
                    process_usage_bytes+=psutil.Process(child_process_id).memory_info().private
                except psutil.NoSuchProcess:
                    continue
            private_bytes_by_generation[process_execution_generation]=process_usage_bytes
            counted_process_ids.update(child_process_ids)
        return ProcessUsageSnapshot(private_bytes_by_generation,(cpu_time_layout[0]+cpu_time_layout[1])/_WINDOWS_TICKS_PER_SECOND)

    def _release_child_group(self,process_execution_generation: int) -> None:
        """Release only the job that matches this execution generation.

        Args:
            process_execution_generation: Unique generation allocated by the instance manager.
        """
        with self._group_state_lock:
            child_group_handle=self._child_groups_by_generation.get(process_execution_generation)
        if not child_group_handle:
            return
        # A venv launcher may signal exit before the interpreter's accounting is drained.
        group_exit_deadline = time.monotonic()+3
        while self._list_group_processes(child_group_handle):
            if time.monotonic()>=group_exit_deadline:
                raise subprocess.TimeoutExpired("process group",3)
            time.sleep(0.01)
        with self._group_state_lock:
            self._child_groups_by_generation.pop(process_execution_generation,None)
            self._windows_kernel_library.CloseHandle(child_group_handle)
        if self.process_exit_callback:
            self.process_exit_callback(process_execution_generation)

    def start_managed_process(self,process_execution_generation: int,managed_process_options: ManagedProcessOptions) -> WindowsProcessSession:
        """Create one dedicated kill-on-close group and never launch unassigned.

        Args:
            process_execution_generation: Unused process generation for memory accounting.
            managed_process_options: Internal trusted options, never a browser command.
        """
        with self._group_state_lock:
            if process_execution_generation in self._child_groups_by_generation or not self._parent_group_handle:
                raise RuntimeError("Invalid worker generation")
            child_group_handle=self._windows_kernel_library.CreateJobObjectW(None,None)
            _check_windows_call(child_group_handle)
            self._child_groups_by_generation[process_execution_generation]=child_group_handle
            try:
                lifetime_limit_layout=_WindowsJobExtendedLimitLayout()
                lifetime_limit_layout.BasicLimitInformation.LimitFlags=_JOB_KILL_ON_CLOSE_MASK
                self._set_group_limits(child_group_handle,_JOB_EXTENDED_LIMITS,lifetime_limit_layout)
                return self._create_group_process(process_execution_generation,child_group_handle,managed_process_options)
            except BaseException:
                self._release_child_group(process_execution_generation)
                raise

    def _create_group_process(self,process_execution_generation: int,child_group_handle: int,managed_process_options: ManagedProcessOptions) -> WindowsProcessSession:
        """Bind jobs and a restricted handle list atomically through STARTUPINFOEXW.

        Args:
            process_execution_generation: Generation whose group is closed on terminal release.
            child_group_handle: Dedicated subgroup created before launching.
            managed_process_options: Argument vector, working directory and explicit streams.
        """
        import msvcrt

        windows_kernel_library=self._windows_kernel_library
        with ExitStack() as parent_pipe_stack, ExitStack() as startup_resource_stack:
            null_device_stream=startup_resource_stack.enter_context(open(os.devnull,"r+b",buffering=0))
            process_input_stream=None
            process_output_stream=None
            input_pipe_handle=output_pipe_handle=error_pipe_handle=msvcrt.get_osfhandle(null_device_stream.fileno())
            if managed_process_options.has_input_pipe:
                read_pipe_descriptor,write_pipe_descriptor=os.pipe()
                startup_resource_stack.callback(os.close,read_pipe_descriptor)
                input_pipe_handle=msvcrt.get_osfhandle(read_pipe_descriptor)
                process_input_stream=parent_pipe_stack.enter_context(os.fdopen(write_pipe_descriptor,"wb"))
            if managed_process_options.has_output_pipe:
                read_pipe_descriptor,write_pipe_descriptor=os.pipe()
                startup_resource_stack.callback(os.close,write_pipe_descriptor)
                output_pipe_handle=msvcrt.get_osfhandle(write_pipe_descriptor)
                process_output_stream=parent_pipe_stack.enter_context(os.fdopen(read_pipe_descriptor,"rb"))
                if managed_process_options.should_merge_errors:
                    error_pipe_handle=output_pipe_handle
            inherited_stream_handles=tuple(dict.fromkeys((input_pipe_handle,output_pipe_handle,error_pipe_handle)))
            for inherited_stream_handle in inherited_stream_handles:
                os.set_handle_inheritable(inherited_stream_handle,True)
            process_startup_layout=_WindowsStartupLayout()
            process_startup_layout.cb=ctypes.sizeof(process_startup_layout)
            process_startup_layout.dwFlags=_STARTUP_STANDARD_HANDLES_MASK
            if managed_process_options.is_window_hidden:
                process_startup_layout.dwFlags|=_STARTUP_SHOW_WINDOW_MASK
            process_startup_layout.hStdInput=input_pipe_handle
            process_startup_layout.hStdOutput=output_pipe_handle
            process_startup_layout.hStdError=error_pipe_handle
            attribute_size_bytes=ctypes.c_size_t()
            windows_kernel_library.InitializeProcThreadAttributeList(None,2,0,ctypes.byref(attribute_size_bytes))
            attribute_list_buffer=ctypes.create_string_buffer(attribute_size_bytes.value)
            _check_windows_call(windows_kernel_library.InitializeProcThreadAttributeList(attribute_list_buffer,2,0,ctypes.byref(attribute_size_bytes)))
            startup_resource_stack.callback(windows_kernel_library.DeleteProcThreadAttributeList,attribute_list_buffer)
            process_startup_layout.lpAttributeList=ctypes.addressof(attribute_list_buffer)
            managed_job_handles=(wintypes.HANDLE*2)(self._parent_group_handle,child_group_handle)
            child_pipe_handles=(wintypes.HANDLE*len(inherited_stream_handles))(*inherited_stream_handles)
            for attribute_kind_code,attribute_value_buffer in ((_PROCESS_JOB_ATTRIBUTE,managed_job_handles),(_PROCESS_HANDLE_ATTRIBUTE,child_pipe_handles)):
                _check_windows_call(windows_kernel_library.UpdateProcThreadAttribute(
                    attribute_list_buffer,0,attribute_kind_code,ctypes.byref(attribute_value_buffer),ctypes.sizeof(attribute_value_buffer),None,None
                ))
            process_creation_flags=_EXTENDED_STARTUP_INFO_MASK|_UNICODE_ENVIRONMENT_MASK
            if managed_process_options.is_window_hidden:
                process_creation_flags|=subprocess.CREATE_NO_WINDOW
            command_line_buffer=ctypes.create_unicode_buffer(subprocess.list2cmdline(managed_process_options.program_command_arguments))
            environment_text_entries=[]
            for environment_key_name,environment_text_value in sorted(managed_process_options.process_environment_values.items(),key=lambda program_environment_entry:program_environment_entry[0].casefold()):
                if "\0" in environment_key_name or "\0" in environment_text_value or "=" in environment_key_name:
                    raise ValueError("Invalid environment entry")
                environment_text_entries.append(f"{environment_key_name}={environment_text_value}")
            process_environment_buffer=ctypes.create_unicode_buffer("\0".join(environment_text_entries)+"\0")
            process_information_record=_WindowsProcessLayout()
            _check_windows_call(windows_kernel_library.CreateProcessW(
                managed_process_options.program_command_arguments[0],command_line_buffer,None,None,True,process_creation_flags,
                process_environment_buffer,str(managed_process_options.working_directory_path),
                ctypes.byref(process_startup_layout),ctypes.byref(process_information_record)
            ))
            windows_kernel_library.CloseHandle(process_information_record.hThread)
            try:
                for assigned_group_handle in managed_job_handles:
                    process_membership_result=wintypes.BOOL()
                    _check_windows_call(windows_kernel_library.IsProcessInJob(process_information_record.hProcess,
                                                                             assigned_group_handle,ctypes.byref(process_membership_result)))
                    if not process_membership_result.value:
                        raise OSError("Missing process membership")
            except BaseException:
                windows_kernel_library.TerminateJobObject(child_group_handle,1)
                windows_kernel_library.CloseHandle(process_information_record.hProcess)
                raise
            parent_pipe_stack.pop_all()
            return WindowsProcessSession(
                windows_kernel_library,process_information_record,child_group_handle,process_input_stream,process_output_stream,
                lambda:self._release_child_group(process_execution_generation),process_execution_generation,
            )

    def close_resource_groups(self) -> None:
        """Release the parent only after every registered owner has shut down."""
        with self._group_state_lock:
            if self._child_groups_by_generation:
                raise RuntimeError("Managed jobs have not drained")
            if self._parent_group_handle:
                self._windows_kernel_library.CloseHandle(self._parent_group_handle)
                self._parent_group_handle=None
