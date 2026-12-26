"""Validate persistent Siril pipe sessions, serialization, and cleanup."""

from __future__ import annotations

import importlib
import os
import shutil
import subprocess
import tempfile
import threading
import time
import types
import uuid
from functools import partial
from pathlib import Path
from unittest.mock import Mock

import numpy
import pytest

from astrophoto_software.siril.adapter import image_bridge, session

SIMULATED_OUTPUT_DESCRIPTOR = 30
SIMULATED_INPUT_DESCRIPTOR = 31


class CancelledSessionError(Exception):
    """Signal cancellation requested by the session command callback."""


class RecordingPipeBuffer:
    """Simulate named pipe endpoints with in-memory buffers and recorded writes."""

    def __init__(self, initial_response_bytes: bytes = b"") -> None:
        """Initialize the in-memory pipe state.

        Args:
            initial_response_bytes: Response bytes already available to readers.
        """
        self._pipe_state_condition = threading.Condition()
        self._pending_response_buffer = bytearray(initial_response_bytes)
        self._is_output_closed = False
        self.written_pipe_chunks: list[bytes] = []
        self.recorded_open_calls: list[tuple[str, int]] = []
        self.closed_pipe_descriptors: list[int] = []
        self.write_response_callback = None

    def open_pipe_endpoint(self, windows_pipe_name: str, file_open_flags: int) -> int:
        """Record one pipe open and return the output or input descriptor.

        Args:
            windows_pipe_name: Named pipe path passed by the session.
            file_open_flags: Operating-system open flags for the pipe endpoint.

        Returns:
            The simulated descriptor for the requested direction.
        """
        self.recorded_open_calls.append((windows_pipe_name, file_open_flags))
        return SIMULATED_OUTPUT_DESCRIPTOR if windows_pipe_name.endswith("-out") else SIMULATED_INPUT_DESCRIPTOR

    def read_pipe_chunk(
        self, pipe_file_descriptor: int, requested_byte_count: int
    ) -> bytes:
        """Return buffered response bytes for the output pipe endpoint.

        Args:
            pipe_file_descriptor: Descriptor requested by the session reader.
            requested_byte_count: Maximum number of bytes requested by the caller.

        Returns:
            Available response bytes, or empty bytes once the output is closed.
        """
        assert pipe_file_descriptor == SIMULATED_OUTPUT_DESCRIPTOR
        with self._pipe_state_condition:
            while not self._pending_response_buffer and not self._is_output_closed:
                self._pipe_state_condition.wait(0.01)
            if not self._pending_response_buffer:
                return b""
            response_byte_chunk = bytes(
                self._pending_response_buffer[:requested_byte_count]
            )
            del self._pending_response_buffer[:requested_byte_count]
            return response_byte_chunk

    def write_pipe_chunk(
        self, pipe_file_descriptor: int, written_command_bytes: bytes
    ) -> int:
        """Record command bytes written to the input pipe and invoke the responder.

        Args:
            pipe_file_descriptor: Descriptor requested by the session writer.
            written_command_bytes: UTF-8 command bytes written to the pipe.

        Returns:
            Number of bytes accepted by the simulated pipe.
        """
        assert pipe_file_descriptor == SIMULATED_INPUT_DESCRIPTOR
        with self._pipe_state_condition:
            self.written_pipe_chunks.append(written_command_bytes)
        write_response_handler = self.write_response_callback
        if write_response_handler is not None:
            write_response_handler(written_command_bytes)
        return len(written_command_bytes)

    def append_response_bytes(self, response_payload_bytes: bytes) -> None:
        """Append response bytes and wake readers waiting on the output pipe.

        Args:
            response_payload_bytes: Response bytes emitted by the simulated Siril.
        """
        with self._pipe_state_condition:
            self._pending_response_buffer.extend(response_payload_bytes)
            self._pipe_state_condition.notify_all()

    def close_output_channel(self) -> None:
        """Mark the output pipe closed and wake readers waiting for data."""
        with self._pipe_state_condition:
            self._is_output_closed = True
            self._pipe_state_condition.notify_all()

    def close_pipe_endpoint(self, pipe_file_descriptor: int) -> None:
        """Record one descriptor closed by the session cleanup.

        Args:
            pipe_file_descriptor: Descriptor being closed by the session.
        """
        self.closed_pipe_descriptors.append(pipe_file_descriptor)


class SimulatedSirilProcessController:
    """Simulate one child Siril process and its subprocess protocol surface."""

    def __init__(self, recording_pipe_pair: RecordingPipeBuffer) -> None:
        """Initialize process state bound to a simulated pipe pair.

        Args:
            recording_pipe_pair: In-memory pipe pair shared with the session.
        """
        self.recorded_pipe_pair = recording_pipe_pair
        self.process_return_code: int | None = None
        self.is_process_killed = False
        self.is_process_waited = False

    def check_process_status(self) -> int | None:
        """Return the simulated process exit code or None while running."""
        return self.process_return_code

    def stop_running_process(self) -> None:
        """Kill the simulated process and close its output pipe channel."""
        self.is_process_killed = True
        self.process_return_code = -9
        self.recorded_pipe_pair.close_output_channel()

    def wait_for_process_exit(self, **wait_process_options) -> int:
        """Record that the session waited and return the simulated exit code.

        Args:
            wait_process_options: Wait keyword options supplied by the session.
        """
        assert wait_process_options["timeout"] > 0
        self.is_process_waited = True
        return (
            self.process_return_code
            if self.process_return_code is not None
            else 1
        )


SimulatedSirilProcessController.poll = SimulatedSirilProcessController.check_process_status
SimulatedSirilProcessController.kill = SimulatedSirilProcessController.stop_running_process
SimulatedSirilProcessController.wait = SimulatedSirilProcessController.wait_for_process_exit


class RecordingWindowsJob:
    """Simulate a Windows job object owning the child Siril process."""

    def __init__(self, recorded_child_process: SimulatedSirilProcessController) -> None:
        """Initialize the simulated job bound to one child process.

        Args:
            recorded_child_process: Simulated process assigned to the job.
        """
        self.recorded_child_process = recorded_child_process
        self.is_process_stopped = False
        self.is_job_handle_closed = False

    def stop_assigned_processes(self) -> None:
        """Stop the assigned process and close its output pipe channel."""
        self.is_process_stopped = True
        self.recorded_child_process.process_return_code = -1
        self.recorded_child_process.recorded_pipe_pair.close_output_channel()

    def close_job_handle(self) -> None:
        """Mark the simulated job handle as closed."""
        self.is_job_handle_closed = True


def _install_recording_pipe(
    monkeypatch_test_fixture,
    temporary_directory_path,
    *,
    initial_response_bytes: bytes = b"ready\n",
    write_response_callback=None,
    should_use_windows_job: bool = True,
):
    """Install recording pipe, process, and job doubles for one session test.

    Args:
        monkeypatch_test_fixture: Pytest monkeypatch fixture applying replacements.
        temporary_directory_path: Pytest temporary directory receiving session files.
        initial_response_bytes: Response bytes available before commands are written.
        write_response_callback: Optional callback responding to written command bytes.
        should_use_windows_job: Whether the simulated job binds the child process.

    Returns:
        Pipe pair, process, recorded Popen calls, recorded jobs, and removed paths.
    """
    recording_pipe_pair = RecordingPipeBuffer(initial_response_bytes)
    siril_process_double = SimulatedSirilProcessController(recording_pipe_pair)
    recorded_popen_calls: list[tuple[list[str], dict[str, object]]] = []
    recorded_windows_jobs: list[RecordingWindowsJob] = []
    removed_workspace_paths: list[Path] = []
    recording_pipe_pair.write_response_callback = write_response_callback

    def record_popen_call(process_command_arguments, **process_keyword_options):
        """Record one subprocess launch request and return the simulated process.

        Args:
            process_command_arguments: Argument vector passed to subprocess.Popen.
            process_keyword_options: Keyword options passed to subprocess.Popen.
        """
        recorded_popen_calls.append(
            (list(process_command_arguments), process_keyword_options)
        )
        return siril_process_double

    def bind_process_to_windows_job(launched_child_process):
        """Bind the simulated process to a recording Windows job when enabled.

        Args:
            launched_child_process: Simulated process passed by the session.
        """
        recording_windows_job = RecordingWindowsJob(launched_child_process)
        recorded_windows_jobs.append(recording_windows_job)
        return recording_windows_job if should_use_windows_job else None

    def remove_test_workspace_directory(workspace_directory_path):
        """Record and remove the session workspace directory.

        Args:
            workspace_directory_path: Workspace directory handed to cleanup.
        """
        removed_workspace_paths.append(workspace_directory_path)
        shutil.rmtree(workspace_directory_path)

    monkeypatch_test_fixture.setattr(session.subprocess, "Popen", record_popen_call)
    monkeypatch_test_fixture.setattr(
        session, "_bind_process_to_windows_job", bind_process_to_windows_job
    )
    monkeypatch_test_fixture.setattr(
        session,
        "os",
        types.SimpleNamespace(
            name=os.name,
            environ=os.environ,
            O_BINARY=getattr(os, "O_BINARY", 0),
            O_RDONLY=os.O_RDONLY,
            O_WRONLY=os.O_WRONLY,
            open=recording_pipe_pair.open_pipe_endpoint,
            read=recording_pipe_pair.read_pipe_chunk,
            write=recording_pipe_pair.write_pipe_chunk,
            close=recording_pipe_pair.close_pipe_endpoint,
        ),
    )
    monkeypatch_test_fixture.setattr(
        session, "remove_workspace_directory", remove_test_workspace_directory
    )
    monkeypatch_test_fixture.setattr(
        session,
        "tempfile",
        types.SimpleNamespace(mkdtemp=partial(tempfile.mkdtemp, dir=temporary_directory_path)),
    )
    return (
        recording_pipe_pair,
        siril_process_double,
        recorded_popen_calls,
        recorded_windows_jobs,
        removed_workspace_paths,
    )


def _build_success_response_callback(recording_pipe_pair):
    """Return a write callback that reports success for each written command.

    Args:
        recording_pipe_pair: Recording pipe buffer receiving response status lines.
    """

    def append_success_response(written_command_bytes: bytes) -> None:
        """Push successful status lines for the command contained in written bytes.

        Args:
            written_command_bytes: UTF-8 command bytes written to the input pipe.
        """
        decoded_command_line = written_command_bytes.decode("utf-8").rstrip("\n")
        siril_command_name = decoded_command_line.partition(" ")[0]
        recording_pipe_pair.append_response_bytes(
            (
                "log: noisy output\n"
                f"status: starting {siril_command_name}\n"
                f"status: success {siril_command_name}\n"
            ).encode()
        )

    return append_success_response


@pytest.fixture(autouse=True)
def siril_session_lifecycle_fixture():
    """Reset the shared Siril session before and after each test."""
    session.shutdown_siril_session()
    yield
    session.shutdown_siril_session()


def test_isolated_environment_sets_session_paths_and_preserves_runtime(
    monkeypatch, tmp_path
):
    """Redirect user and cache paths while keeping unrelated environment values."""
    local_app_data_path = tmp_path / "local-app-data"
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data_path))
    monkeypatch.setenv("KEEP_ME", "preserved")
    workspace_directory_path = tmp_path / "work"
    isolated_environment_values = session.build_isolated_siril_environment(
        workspace_directory_path
    )

    for environment_variable_name in (
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "XDG_CONFIG_HOME",
        "XDG_CACHE_HOME",
        "TEMP",
        "TMP",
    ):
        assert (
            isolated_environment_values[environment_variable_name]
            == str(workspace_directory_path)
        )
    assert isolated_environment_values["KEEP_ME"] == "preserved"
    if os.name == "nt":
        assert isolated_environment_values["XDG_DATA_HOME"] == str(
            local_app_data_path
        )


def test_run_uses_one_isolated_pipe_process_and_confirms_each_command(
    monkeypatch, tmp_path
):
    """Start one isolated pipe process, confirm every command, and clean up."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"one")
    (
        recording_pipe_pair,
        siril_process_double,
        recorded_popen_calls,
        recorded_windows_jobs,
        removed_workspace_paths,
    ) = _install_recording_pipe(monkeypatch, tmp_path)
    recording_pipe_pair.write_response_callback = _build_success_response_callback(
        recording_pipe_pair
    )
    siril_command_lines = (
        'load "C:/images/input.fits"',
        "autostretch -linked -2.8 0.25",
        'save "C:/work/result"',
        "close",
    )

    session.run_siril_commands(
        executable_file_path,
        siril_command_lines,
        cancellation_check_callback=lambda: None,
        operation_timeout_seconds=2.0,
    )

    assert len(recorded_popen_calls) == 1
    process_command_arguments, process_keyword_options = recorded_popen_calls[0]
    session_directory_path = Path(process_keyword_options["cwd"])
    initialization_file_path = session_directory_path / "siril.ini"
    assert process_command_arguments[:5] == [
        str(executable_file_path.resolve()),
        "--initfile",
        str(initialization_file_path),
        "--offline",
        "--pipe",
    ]
    assert session_directory_path.name.startswith("siril-session-")
    assert not list(tmp_path.glob("astrophoto-siril-*"))
    assert initialization_file_path.read_bytes() == (
        b"[core]\nforce_16bit=false\n"
    )
    assert process_keyword_options[
        "env"
    ] == session.build_isolated_siril_environment(
        session_directory_path
    )
    assert process_keyword_options["stdin"] == subprocess.DEVNULL
    assert process_keyword_options["stdout"] == subprocess.DEVNULL
    assert process_keyword_options["stderr"] == subprocess.DEVNULL
    assert process_keyword_options["shell"] is False
    assert (
        process_keyword_options["creationflags"]
        == session.WINDOWS_PROCESS_CREATION_FLAGS
    )

    input_pipe_name = process_command_arguments[
        process_command_arguments.index("--inpipe") + 1
    ]
    output_pipe_name = process_command_arguments[
        process_command_arguments.index("--outpipe") + 1
    ]
    for recorded_pipe_name, pipe_name_suffix in (
        (input_pipe_name, "-in"),
        (output_pipe_name, "-out"),
    ):
        pipe_name_prefix = r"\\.\pipe\astrophoto-"
        assert recorded_pipe_name.startswith(
            pipe_name_prefix
        ) and recorded_pipe_name.endswith(pipe_name_suffix)
        pipe_session_token = recorded_pipe_name[
            len(pipe_name_prefix) : -len(pipe_name_suffix)
        ]
        assert uuid.UUID(hex=pipe_session_token).version == 4
    assert [
        opened_pipe_name
        for opened_pipe_name, pipe_open_flags in recording_pipe_pair.recorded_open_calls
    ] == [output_pipe_name, input_pipe_name]
    assert recording_pipe_pair.written_pipe_chunks == [
        (siril_command_line + "\n").encode("utf-8")
        for siril_command_line in siril_command_lines
    ]

    session.shutdown_siril_session()

    assert (
        len(recorded_windows_jobs) == 1
        and recorded_windows_jobs[0].is_process_stopped
        and recorded_windows_jobs[0].is_job_handle_closed
    )
    assert siril_process_double.is_process_waited
    assert sorted(recording_pipe_pair.closed_pipe_descriptors) == [SIMULATED_OUTPUT_DESCRIPTOR, SIMULATED_INPUT_DESCRIPTOR]
    assert removed_workspace_paths == [session_directory_path]
    assert not session_directory_path.exists()


def test_image_worker_releases_session_on_failed_exchange(monkeypatch, tmp_path):
    """Start the worker over a simulated command pipe and release it on an error reply."""
    siril_executable_path = tmp_path / "siril-cli.exe"
    siril_executable_path.touch()
    recording_pipe_pair, siril_process_double, recorded_popen_calls, recorded_windows_jobs, removed_workspace_paths = (
        _install_recording_pipe(monkeypatch, tmp_path)
    )
    recording_pipe_pair.write_response_callback = _build_success_response_callback(recording_pipe_pair)
    worker_connection_mock = Mock()
    worker_connection_mock.recv_bytes.side_effect = [b'[123, "python", "prefix", "sirilpy"]', b'[1, "ValueError"]']
    connect_worker_mock = Mock(return_value=worker_connection_mock)
    monkeypatch.setattr(image_bridge, "Client", connect_worker_mock)
    monkeypatch.setattr(image_bridge, "tempfile", session.tempfile)
    monkeypatch.setenv("PYTHONPATH", "host-only")
    siril_process_double.pid = 456
    image_exchange_adapter = image_bridge.SirilImageExchangeAdapter()
    with pytest.raises(RuntimeError, match="Siril worker failed: ValueError"):
        image_exchange_adapter.run_siril_autostretch_exchange(
            siril_executable_path,
            numpy.zeros((1, 5, 7, 1), dtype=numpy.float32),
            shadows_clipping_value=-2.8,
            target_background_value=0.25,
            is_linked_channels=True,
            operation_cancellation_callback=lambda: None,
        )
    ((_, process_launch_options),) = recorded_popen_calls
    siril_process_environment = process_launch_options["env"]
    assert "PYTHONPATH" not in siril_process_environment
    assert connect_worker_mock.call_args.kwargs["authkey"].hex() == siril_process_environment["ASTROPHOTO_WORKER_KEY"]
    assert recording_pipe_pair.written_pipe_chunks[0] == b"load blank.fit\n"
    assert recording_pipe_pair.written_pipe_chunks[1].startswith(b'pyscript -async "')
    worker_connection_mock.close.assert_called_once_with()
    assert siril_process_double.is_process_waited
    assert recorded_windows_jobs[0].is_job_handle_closed
    assert removed_workspace_paths == [process_launch_options["cwd"]]
    assert not removed_workspace_paths[0].exists()
    assert not image_exchange_adapter.worker_request_lock.locked()


@pytest.mark.parametrize(
    ("siril_command_line", "status_reply_bytes", "expected_error_message"),
    [
        (
            'load "C:/images/input.fits"',
            b"status: success save\n",
            "Siril session reported an unexpected command status",
        ),
        (
            'load "C:/images/input.fits"',
            b"status: error save\n",
            "Siril session reported an unexpected command status",
        ),
        (
            'load "C:/images/input.fits"',
            b"status: success loader\n",
            "Siril session reported an unexpected command status",
        ),
        (
            'load "C:/images/input.fits"',
            b"status: success load extra\n",
            "Siril session reported an unexpected command status",
        ),
        (
            'load "C:/images/input.fits"',
            b"status: starting save\n",
            "Siril session reported an unexpected command status",
        ),
        (
            'load "C:/images/input.fits"',
            b"status: completed load\n",
            "Siril session reported an unexpected command status",
        ),
        (
            'load "C:/images/input.fits"',
            b"status: busy\n",
            "Siril session reported an unexpected command status",
        ),
        ('load "C:/images/input.fits"', b"status: success load\n", None),
        (
            'load "C:/images/input.fits"',
            b"status: error load\n",
            "Siril command failed",
        ),
        (
            'load "C:/images/input.fits"',
            b"status: success\n",
            "Siril session reported an unexpected command status",
        ),
    ],
)
def test_status_matches_command_name_and_errors_do_not_echo_input(
    monkeypatch,
    tmp_path,
    siril_command_line,
    status_reply_bytes,
    expected_error_message,
):
    """Accept matching success statuses and reject errors without echoing input."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"one")
    (
        recording_pipe_pair,
        _siril_process_double,
        _recorded_popen_calls,
        _recorded_windows_jobs,
        removed_workspace_paths,
    ) = _install_recording_pipe(monkeypatch, tmp_path)
    recording_pipe_pair.write_response_callback = (
        lambda recorded_command_bytes: recording_pipe_pair.append_response_bytes(
            status_reply_bytes
        )
    )

    run_load_command = partial(
        session.run_siril_commands,
        executable_file_path,
        (siril_command_line,),
        cancellation_check_callback=lambda: None,
        operation_timeout_seconds=1.0,
    )
    if expected_error_message is None:
        run_load_command()
        session.shutdown_siril_session()
    else:
        with pytest.raises(RuntimeError) as raised_runtime_error:
            run_load_command()
        assert str(raised_runtime_error.value) == expected_error_message
        assert "load" not in str(raised_runtime_error.value)
        assert "C:/" not in str(raised_runtime_error.value)
        assert session._SHARED_PIPE_SESSION_SLOTS[0] is None
    assert len(removed_workspace_paths) == 1


@pytest.mark.parametrize(
    "status_reply_bytes",
    [
        b"  status :\tsuccess   load \r\n",
        b"status:success load\n",
        (
            b"log: status: success save\nstatus: starting load\nprogress: 50%\n\n"
            b"status:\t success \t load \r\n"
        ),
    ],
)
def test_command_status_tolerates_whitespace_and_ignores_logs(
    monkeypatch, tmp_path, status_reply_bytes
):
    """Parse status lines despite whitespace variation and unrelated log lines."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"one")
    (
        recording_pipe_pair,
        _siril_process_double,
        _recorded_popen_calls,
        _recorded_windows_jobs,
        removed_workspace_paths,
    ) = _install_recording_pipe(monkeypatch, tmp_path)
    recording_pipe_pair.write_response_callback = (
        lambda recorded_command_bytes: recording_pipe_pair.append_response_bytes(
            status_reply_bytes
        )
    )

    session.run_siril_commands(
        executable_file_path,
        ('load "C:/images/input.fits"',),
        cancellation_check_callback=lambda: None,
        operation_timeout_seconds=1.0,
    )
    session.shutdown_siril_session()

    assert len(removed_workspace_paths) == 1


def test_status_error_destroys_session_and_next_call_rebuilds(
    monkeypatch, tmp_path
):
    """Destroy the shared session after a command error and rebuild on demand."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"one")
    (
        first_pipe_pair,
        _first_process_worker,
        recorded_popen_calls,
        recorded_windows_jobs,
        removed_workspace_paths,
    ) = _install_recording_pipe(monkeypatch, tmp_path)
    first_pipe_pair.write_response_callback = (
        lambda recorded_command_bytes: first_pipe_pair.append_response_bytes(
            b"status: error load\n"
        )
    )

    with pytest.raises(RuntimeError, match="Siril command failed"):
        session.run_siril_commands(
            executable_file_path,
            ("load source",),
            cancellation_check_callback=lambda: None,
            operation_timeout_seconds=1.0,
        )
    assert session._SHARED_PIPE_SESSION_SLOTS[0] is None
    assert (
        recorded_windows_jobs[0].is_process_stopped
        and recorded_windows_jobs[0].is_job_handle_closed
    )
    assert len(removed_workspace_paths) == 1

    _install_counting_siril_session(monkeypatch, tmp_path)

    session.run_siril_commands(
        executable_file_path,
        ("load source",),
        cancellation_check_callback=lambda: None,
        operation_timeout_seconds=1.0,
    )

    assert len(recorded_popen_calls) == 1
    assert len(CountingSirilSession.created_session_instances) == 1
    session.shutdown_siril_session()
    assert CountingSirilSession.created_session_instances[0].is_session_closed


def test_timeout_and_cancel_destroy_pipe_session_and_release_workspace(
    monkeypatch, tmp_path
):
    """Destroy the pipe session on timeout or cancellation and release its workspace."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"one")
    monkeypatch.setattr(session, "_POLL_INTERVAL_SECONDS", 0.001)

    (
        recording_pipe_pair,
        siril_process_double,
        _recorded_popen_calls,
        recorded_windows_jobs,
        removed_workspace_paths,
    ) = _install_recording_pipe(monkeypatch, tmp_path)

    with pytest.raises(TimeoutError, match="exceeded"):
        session.run_siril_commands(
            executable_file_path,
            ("load source",),
            cancellation_check_callback=lambda: None,
            operation_timeout_seconds=0.02,
        )
    assert (
        recorded_windows_jobs[0].is_process_stopped
        and recorded_windows_jobs[0].is_job_handle_closed
    )
    assert siril_process_double.is_process_waited
    assert len(removed_workspace_paths) == 1

    cancellation_requested_event = threading.Event()
    _, cancel_process_worker, _, cancelled_process_jobs, cancelled_workspace_paths = _install_recording_pipe(
        monkeypatch, tmp_path, write_response_callback=lambda recorded_command_bytes: cancellation_requested_event.set()
    )

    def raise_requested_cancellation() -> None:
        """Raise cancellation once the first command write has occurred."""
        if cancellation_requested_event.is_set():
            raise CancelledSessionError("stop")

    with pytest.raises(CancelledSessionError, match="stop"):
        session.run_siril_commands(
            executable_file_path,
            ("load source",),
            cancellation_check_callback=raise_requested_cancellation,
            operation_timeout_seconds=1.0,
        )
    (cancel_windows_job,) = cancelled_process_jobs
    assert cancel_windows_job.is_process_stopped and cancel_windows_job.is_job_handle_closed
    assert cancel_process_worker.is_process_waited
    assert len(cancelled_workspace_paths) == 1
    assert not list(tmp_path.glob("siril-session-*"))


def test_eof_reports_exit_code_without_path_and_reaps_without_job(
    monkeypatch, tmp_path
):
    """Report the process exit code on EOF and reap it when no job is available."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"one")
    (
        recording_pipe_pair,
        siril_process_double,
        _recorded_popen_calls,
        _recorded_windows_jobs,
        removed_workspace_paths,
    ) = _install_recording_pipe(
        monkeypatch, tmp_path, should_use_windows_job=False
    )

    def stop_process_after_command_write(written_command_bytes: bytes) -> None:
        """Set an exit code and close the output pipe after receiving a command.

        Args:
            written_command_bytes: Command bytes written to the input pipe.
        """
        siril_process_double.process_return_code = 7
        recording_pipe_pair.close_output_channel()

    recording_pipe_pair.write_response_callback = (
        stop_process_after_command_write
    )
    with pytest.raises(RuntimeError, match="exit code 7") as raised_runtime_error:
        session.run_siril_commands(
            executable_file_path,
            ("load C:/private/image.fits",),
            cancellation_check_callback=lambda: None,
            operation_timeout_seconds=1.0,
        )
    assert "C:/" not in str(raised_runtime_error.value)
    assert (
        not siril_process_double.is_process_killed
        and siril_process_double.is_process_waited
    )
    assert len(removed_workspace_paths) == 1


def test_startup_waits_through_logs_and_blank_lines_for_ready(
    monkeypatch, tmp_path
):
    """Ignore startup logs and blank lines until the ready response arrives."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"one")
    (
        recording_pipe_pair,
        siril_process_double,
        recorded_popen_calls,
        recorded_windows_jobs,
        removed_workspace_paths,
    ) = _install_recording_pipe(
        monkeypatch,
        tmp_path,
        initial_response_bytes=b"log: loading profile\n\n   \nprogress 10%\nready\n",
    )
    recording_pipe_pair.write_response_callback = _build_success_response_callback(
        recording_pipe_pair
    )

    session.run_siril_commands(
        executable_file_path,
        ("ping",),
        cancellation_check_callback=lambda: None,
        operation_timeout_seconds=1.0,
    )
    session.shutdown_siril_session()

    assert len(recorded_popen_calls) == 1
    assert (
        recorded_windows_jobs[0].is_process_stopped
        and recorded_windows_jobs[0].is_job_handle_closed
    )
    assert siril_process_double.is_process_waited
    assert len(removed_workspace_paths) == 1


@pytest.mark.parametrize(
    ("initial_response_bytes", "expected_error_message"),
    [
        (b"log: booting\n\nstatus: error startup\n", "error before ready"),
        (
            b"log: booting\nstatus: completed startup\n",
            "unexpected status before ready",
        ),
        (b"status:\n", "unexpected status before ready"),
    ],
)
def test_startup_fails_immediately_on_protocol_error_or_unknown_status(
    monkeypatch,
    tmp_path,
    initial_response_bytes,
    expected_error_message,
):
    """Fail startup immediately on protocol errors or unknown status lines."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"one")
    (
        _recording_pipe_pair,
        siril_process_double,
        _recorded_popen_calls,
        recorded_windows_jobs,
        removed_workspace_paths,
    ) = _install_recording_pipe(
        monkeypatch, tmp_path, initial_response_bytes=initial_response_bytes
    )

    with pytest.raises(RuntimeError, match=expected_error_message):
        session.run_siril_commands(
            executable_file_path,
            ("load source",),
            cancellation_check_callback=lambda: None,
            operation_timeout_seconds=1.0,
        )

    assert session._SHARED_PIPE_SESSION_SLOTS[0] is None
    assert (
        recorded_windows_jobs[0].is_process_stopped
        and recorded_windows_jobs[0].is_job_handle_closed
    )
    assert siril_process_double.is_process_waited
    assert len(removed_workspace_paths) == 1


class CountingSirilSession:
    """Record Siril session use for lifecycle assertions."""

    created_session_instances: list[CountingSirilSession] = []
    should_fail_next_command_batch = False

    def __init__(
        self,
        executable_filesystem_path: Path,
        executable_file_identity,
        workspace_directory_path: Path,
    ) -> None:
        """Initialize one counting session double.

        Args:
            executable_filesystem_path: Executable path requested by the session owner.
            executable_file_identity: File identity tuple used for reuse checks.
            workspace_directory_path: Isolated directory owned by this session.
        """
        self.executable_filesystem_path = executable_filesystem_path
        self.executable_file_identity = executable_file_identity
        self.workspace_directory_path = workspace_directory_path
        self.recorded_command_batches: list[tuple[str, ...]] = []
        self.is_session_closed = False
        self.is_session_alive = True
        self.created_session_instances.append(self)

    def start_siril_process(self, **start_process_options) -> None:
        """Accept startup options without launching a real process.

        Args:
            start_process_options: Process startup keyword arguments supplied by the owner.
        """
        pass

    def has_matching_executable_state(
        self, candidate_executable_path: Path, candidate_executable_identity
    ) -> bool:
        """Report whether the requested executable matches this session.

        Args:
            candidate_executable_path: Executable path requested by the session owner.
            candidate_executable_identity: Current file identity tuple for that path.
        """
        return (
            self.executable_filesystem_path == candidate_executable_path
            and self.executable_file_identity == candidate_executable_identity
        )

    def is_process_running(self) -> bool:
        """Report whether this simulated session still considers its process alive."""
        return self.is_session_alive

    def run_command_batch(
        self, siril_command_lines: tuple[str, ...], **batch_execution_options
    ) -> None:
        """Record a command batch unless the next run should fail.

        Args:
            siril_command_lines: Ordered command lines requested for the session.
            batch_execution_options: Batch keyword options supplied by the owner.
        """
        if type(self).should_fail_next_command_batch:
            type(self).should_fail_next_command_batch = False
            raise RuntimeError("failed")
        self.recorded_command_batches.append(siril_command_lines)

    def close_pipe_resources(self) -> None:
        """Mark the session closed and remove its temporary directory."""
        self.is_session_closed = True
        self.is_session_alive = False
        shutil.rmtree(self.workspace_directory_path, ignore_errors=True)


def _install_counting_siril_session(
    monkeypatch_test_fixture, temporary_directory_path
):
    """Install the counting pipe session double and isolated temporary directory.

    Args:
        monkeypatch_test_fixture: Pytest monkeypatch fixture applying replacements.
        temporary_directory_path: Pytest temporary directory receiving session files.
    """
    CountingSirilSession.created_session_instances = []
    CountingSirilSession.should_fail_next_command_batch = False
    monkeypatch_test_fixture.setattr(
        session, "_SirilCommandPipeSession", CountingSirilSession
    )
    monkeypatch_test_fixture.setattr(
        session,
        "tempfile",
        types.SimpleNamespace(mkdtemp=partial(tempfile.mkdtemp, dir=temporary_directory_path)),
    )


def test_reuses_across_instances_and_rebuilds_on_file_exit_or_error_change(
    monkeypatch, tmp_path
):
    """Reuse one session across calls and rebuild when executable state or health changes."""
    _install_counting_siril_session(monkeypatch, tmp_path)
    first_executable_path = tmp_path / "first-siril-cli.exe"
    second_executable_path = tmp_path / "second-siril-cli.exe"
    first_executable_path.write_bytes(b"one")
    second_executable_path.write_bytes(b"two")

    run_session_commands = partial(
        session.run_siril_commands,
        cancellation_check_callback=lambda: None,
        operation_timeout_seconds=1.0,
    )
    run_session_commands(first_executable_path, ("ping",))
    run_session_commands(first_executable_path, ("close",))
    assert len(CountingSirilSession.created_session_instances) == 1
    assert CountingSirilSession.created_session_instances[
        0
    ].recorded_command_batches == [("ping",), ("close",)]

    first_executable_path.write_bytes(b"changed executable")
    run_session_commands(first_executable_path, ("ping",))
    assert len(CountingSirilSession.created_session_instances) == 2
    assert CountingSirilSession.created_session_instances[0].is_session_closed

    run_session_commands(second_executable_path, ("ping",))
    assert len(CountingSirilSession.created_session_instances) == 3
    assert CountingSirilSession.created_session_instances[1].is_session_closed

    CountingSirilSession.created_session_instances[-1].is_session_alive = False
    run_session_commands(second_executable_path, ("ping",))
    assert len(CountingSirilSession.created_session_instances) == 4
    assert CountingSirilSession.created_session_instances[2].is_session_closed

    CountingSirilSession.should_fail_next_command_batch = True
    with pytest.raises(RuntimeError, match="failed"):
        run_session_commands(second_executable_path, ("ping",))
    assert session._SHARED_PIPE_SESSION_SLOTS[0] is None
    assert CountingSirilSession.created_session_instances[-1].is_session_closed

    run_session_commands(second_executable_path, ("ping",))
    assert len(CountingSirilSession.created_session_instances) == 5
    session.shutdown_siril_session()
    session.shutdown_siril_session()
    assert CountingSirilSession.created_session_instances[-1].is_session_closed


def test_lock_wait_is_serial_and_cancellable_and_times_out(monkeypatch, tmp_path):
    """Serialize concurrent session access with cancellation and timeout support."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"one")
    _install_counting_siril_session(monkeypatch, tmp_path)
    monkeypatch.setattr(session, "_POLL_INTERVAL_SECONDS", 0.001)
    first_run_entered_event = threading.Event()
    first_run_release_event = threading.Event()
    original_command_batch = CountingSirilSession.run_command_batch

    def run_blocking_command_batch(
        counting_session_instance, siril_command_lines, **batch_execution_options
    ):
        """Block the first batch until released and delegate remaining batches.

        Args:
            counting_session_instance: Counting session instance receiving the batch.
            siril_command_lines: Ordered command lines requested for the session.
            batch_execution_options: Batch keyword options supplied by the owner.
        """
        if siril_command_lines == ("first",):
            first_run_entered_event.set()
            assert first_run_release_event.wait(2.0)
        return original_command_batch(
            counting_session_instance, siril_command_lines, **batch_execution_options
        )

    monkeypatch.setattr(
        CountingSirilSession, "run_command_batch", run_blocking_command_batch
    )
    captured_worker_errors: list[BaseException] = []

    def run_first_session_batch() -> None:
        """Run the first session batch and capture any worker thread error."""
        try:
            session.run_siril_commands(
                executable_file_path,
                ("first",),
                cancellation_check_callback=lambda: None,
                operation_timeout_seconds=2.0,
            )
        except BaseException as captured_worker_error:  # pragma: no cover - diagnostic guard
            captured_worker_errors.append(captured_worker_error)

    first_batch_thread = threading.Thread(target=run_first_session_batch)
    first_batch_thread.start()
    assert first_run_entered_event.wait(1.0)

    def raise_waiting_cancellation() -> None:
        """Raise cancellation while waiting for the held session lock."""
        raise CancelledSessionError("waiting")

    with pytest.raises(CancelledSessionError, match="waiting"):
        session.run_siril_commands(
            executable_file_path,
            ("second",),
            cancellation_check_callback=raise_waiting_cancellation,
            operation_timeout_seconds=1.0,
        )

    lock_wait_start_seconds = time.monotonic()
    with pytest.raises(TimeoutError, match="exceeded"):
        session.run_siril_commands(
            executable_file_path,
            ("second",),
            cancellation_check_callback=lambda: None,
            operation_timeout_seconds=0.03,
        )
    assert time.monotonic() - lock_wait_start_seconds < 0.5

    first_run_release_event.set()
    first_batch_thread.join(2.0)
    assert not first_batch_thread.is_alive()
    assert captured_worker_errors == []
    assert len(CountingSirilSession.created_session_instances) == 1
    assert CountingSirilSession.created_session_instances[
        0
    ].recorded_command_batches == [("first",)]


@pytest.mark.parametrize(
    (
        "siril_command_lines",
        "operation_cancellation_callback",
        "operation_timeout_seconds",
        "expected_error_type",
    ),
    [
        (("ok",), None, 1.0, TypeError),
        (("",), lambda: None, 1.0, ValueError),
        (("bad\nnext",), lambda: None, 1.0, ValueError),
        (("bad\rnext",), lambda: None, 1.0, ValueError),
        (("bad\0next",), lambda: None, 1.0, ValueError),
        (("ok", "second\0bad"), lambda: None, 1.0, ValueError),
        (("ok",), lambda: None, 0.0, ValueError),
        (("ok",), lambda: None, float("nan"), ValueError),
    ],
)
def test_invalid_input_is_rejected_before_spawn(
    monkeypatch,
    tmp_path,
    siril_command_lines,
    operation_cancellation_callback,
    operation_timeout_seconds,
    expected_error_type,
):
    """Reject invalid commands, cancellation callbacks, and timeouts before spawning."""
    executable_file_path = tmp_path / "siril-cli.exe"
    executable_file_path.write_bytes(b"one")
    monkeypatch.setattr(
        session.subprocess,
        "Popen",
        lambda *ignored_call_arguments, **ignored_keyword_arguments: pytest.fail(
            "spawned"
        ),
    )

    with pytest.raises(expected_error_type):
        session.run_siril_commands(
            executable_file_path,
            siril_command_lines,
            cancellation_check_callback=operation_cancellation_callback,
            operation_timeout_seconds=operation_timeout_seconds,
        )


def test_atexit_registers_shutdown(monkeypatch):
    """Register shared session shutdown for interpreter exit on module import."""
    registered_atexit_callbacks: list[object] = []
    with monkeypatch.context() as monkeypatch_test_context:
        monkeypatch_test_context.setattr(
            session.atexit, "register", registered_atexit_callbacks.append
        )
        reloaded_session_module = importlib.reload(session)
        assert registered_atexit_callbacks == [
            reloaded_session_module.shutdown_siril_session
        ]
    importlib.reload(session)
