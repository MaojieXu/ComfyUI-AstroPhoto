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
from pathlib import Path

import pytest

from astrophoto_software.siril import session


class _Cancelled(Exception):
    pass


class _PipePair:
    def __init__(self, initial: bytes = b"") -> None:
        self._condition = threading.Condition()
        self._buffer = bytearray(initial)
        self._closed = False
        self.writes: list[bytes] = []
        self.open_calls: list[tuple[str, int]] = []
        self.closed_fds: list[int] = []
        self.on_write = None

    def open(self, path: str, flags: int) -> int:
        self.open_calls.append((path, flags))
        return 30 if path.endswith("-out") else 31

    def read(self, fd: int, size: int) -> bytes:
        assert fd == 30
        with self._condition:
            while not self._buffer and not self._closed:
                self._condition.wait(0.01)
            if not self._buffer:
                return b""
            data = bytes(self._buffer[:size])
            del self._buffer[:size]
            return data

    def write(self, fd: int, data: bytes) -> int:
        assert fd == 31
        with self._condition:
            self.writes.append(bytes(data))
        callback = self.on_write
        if callback is not None:
            callback(bytes(data))
        return len(data)

    def push(self, data: bytes) -> None:
        with self._condition:
            self._buffer.extend(data)
            self._condition.notify_all()

    def close_output(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify_all()

    def close(self, fd: int) -> None:
        self.closed_fds.append(fd)


class _FakeProcess:
    def __init__(self, pair: _PipePair) -> None:
        self.pair = pair
        self.returncode: int | None = None
        self.killed = False
        self.waited = False

    def poll(self) -> int | None:
        return self.returncode

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9
        self.pair.close_output()

    def wait(self, timeout: float) -> int:
        assert timeout > 0
        self.waited = True
        return self.returncode if self.returncode is not None else 1


class _FakeJob:
    def __init__(self, process: _FakeProcess) -> None:
        self.process = process
        self.terminated = False
        self.closed = False

    def terminate(self) -> None:
        self.terminated = True
        self.process.returncode = -1
        self.process.pair.close_output()

    def close(self) -> None:
        self.closed = True


def _install_pipe(
    monkeypatch,
    tmp_path: Path,
    *,
    initial: bytes = b"ready\n",
    respond=None,
    use_job: bool = True,
):
    pair = _PipePair(initial)
    process = _FakeProcess(pair)
    popen_calls: list[tuple[list[str], dict[str, object]]] = []
    jobs: list[_FakeJob] = []
    removed: list[Path] = []
    pair.on_write = respond
    tempfile_module = tempfile

    def fake_popen(args, **options):
        popen_calls.append((list(args), options))
        return process

    def bind_job(started: _FakeProcess):
        job = _FakeJob(started)
        jobs.append(job)
        return job if use_job else None

    def connect(path: str, flags: int, **options: object) -> int:
        cancel = options["cancel"]
        assert callable(cancel)
        cancel()
        return pair.open(path, flags)

    def remove(workdir: Path) -> None:
        removed.append(workdir)
        shutil.rmtree(workdir)

    monkeypatch.setattr(session.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(session, "_bind_job", bind_job)
    monkeypatch.setattr(session, "_connect_pipe", connect)
    monkeypatch.setattr(session.os, "read", pair.read)
    monkeypatch.setattr(session.os, "write", pair.write)
    monkeypatch.setattr(session.os, "close", pair.close)
    monkeypatch.setattr(session, "remove_workspace", remove)
    monkeypatch.setattr(
        session,
        "tempfile",
        types.SimpleNamespace(mkdtemp=lambda prefix: tempfile_module.mkdtemp(prefix=prefix, dir=tmp_path)),
    )
    return pair, process, popen_calls, jobs, removed


def _respond_success(pair: _PipePair):
    def respond(data: bytes) -> None:
        command = data.decode("utf-8").rstrip("\n")
        name = command.partition(" ")[0]
        pair.push(f"log: noisy output\nstatus: starting {name}\nstatus: success {name}\n".encode())

    return respond


@pytest.fixture(autouse=True)
def _shutdown_session():
    session.shutdown()
    yield
    session.shutdown()


def test_isolated_environment_sets_session_paths_and_preserves_runtime(monkeypatch, tmp_path):
    local = tmp_path / "local-app-data"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("KEEP_ME", "preserved")
    workdir = tmp_path / "work"

    env = session.isolated_environment(workdir)

    for key in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "TEMP", "TMP"):
        assert env[key] == str(workdir)
    assert env["KEEP_ME"] == "preserved"
    if os.name == "nt":
        assert env["XDG_DATA_HOME"] == str(local)


def test_run_uses_one_isolated_pipe_process_and_confirms_each_command(monkeypatch, tmp_path):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"one")
    pair, process, popen_calls, jobs, removed = _install_pipe(monkeypatch, tmp_path)
    pair.on_write = _respond_success(pair)
    commands = (
        'load "C:/images/input.fits"',
        "autostretch -linked -2.8 0.25",
        'save "C:/work/result"',
        "close",
    )

    session.run(executable, commands, cancel=lambda: None, timeout=2.0)

    assert len(popen_calls) == 1
    args, options = popen_calls[0]
    assert args[:5] == [str(executable.resolve()), "--initfile", str(args[2]), "--offline", "--pipe"]
    session_dir = Path(options["cwd"])
    assert session_dir == Path(args[2]).parent
    assert session_dir.name.startswith("siril-session-")
    assert not list(tmp_path.glob("astrophoto-siril-*"))
    assert Path(args[2]).read_bytes() == b"[core]\nforce_16bit=false\n"
    assert options["env"] == session.isolated_environment(session_dir)
    assert options["stdin"] == subprocess.DEVNULL
    assert options["stdout"] == subprocess.DEVNULL
    assert options["stderr"] == subprocess.DEVNULL
    assert options["shell"] is False
    assert options["creationflags"] == session._CREATION_FLAGS

    in_name = args[args.index("--inpipe") + 1]
    out_name = args[args.index("--outpipe") + 1]
    for name, suffix in ((in_name, "-in"), (out_name, "-out")):
        prefix = r"\\.\pipe\astrophoto-"
        assert name.startswith(prefix) and name.endswith(suffix)
        token = name[len(prefix) : -len(suffix)]
        assert uuid.UUID(hex=token).version == 4
    assert [path for path, _ in pair.open_calls] == [out_name, in_name]
    assert pair.writes == [(command + "\n").encode("utf-8") for command in commands]

    session.shutdown()

    assert len(jobs) == 1 and jobs[0].terminated and jobs[0].closed
    assert process.waited
    assert set(pair.closed_fds) == {30, 31}
    assert removed == [session_dir]
    assert not session_dir.exists()


@pytest.mark.parametrize(
    ("command", "reply", "message"),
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
        ('load "C:/images/input.fits"', b"status: error load\n", "Siril command failed"),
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
    command,
    reply,
    message,
):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"one")
    pair, _process, _popen_calls, _jobs, removed = _install_pipe(monkeypatch, tmp_path)
    pair.on_write = lambda _data: pair.push(reply)

    if message is None:
        session.run(executable, (command,), cancel=lambda: None, timeout=1.0)
        session.shutdown()
    else:
        with pytest.raises(RuntimeError) as error:
            session.run(executable, (command,), cancel=lambda: None, timeout=1.0)
        assert str(error.value) == message
        assert "load" not in str(error.value)
        assert "C:/" not in str(error.value)
        assert session._session is None
    assert len(removed) == 1


@pytest.mark.parametrize(
    "reply",
    [
        b"  status :\tsuccess   load \r\n",
        b"status:success load\n",
        (
            b"log: status: success save\n"
            b"status: starting load\n"
            b"progress: 50%\n"
            b"\n"
            b"status:\t success \t load \r\n"
        ),
    ],
)
def test_command_status_tolerates_whitespace_and_ignores_logs(monkeypatch, tmp_path, reply):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"one")
    pair, _process, _popen_calls, _jobs, removed = _install_pipe(monkeypatch, tmp_path)
    pair.on_write = lambda _data: pair.push(reply)

    session.run(executable, ('load "C:/images/input.fits"',), cancel=lambda: None, timeout=1.0)
    session.shutdown()

    assert len(removed) == 1


def test_status_error_destroys_session_and_next_call_rebuilds(monkeypatch, tmp_path):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"one")
    first_pair, first_process, popen_calls, jobs, removed = _install_pipe(monkeypatch, tmp_path)
    first_pair.on_write = lambda _data: first_pair.push(b"status: error load\n")

    with pytest.raises(RuntimeError, match="Siril command failed"):
        session.run(executable, ("load source",), cancel=lambda: None, timeout=1.0)
    assert session._session is None
    assert jobs[0].terminated and jobs[0].closed
    assert len(removed) == 1

    _CountingSession.created = []
    _CountingSession.fail_next = False
    tempfile_module = tempfile
    monkeypatch.setattr(session, "_PipeSession", _CountingSession)
    monkeypatch.setattr(
        session,
        "tempfile",
        types.SimpleNamespace(mkdtemp=lambda prefix: tempfile_module.mkdtemp(prefix=prefix, dir=tmp_path)),
    )

    session.run(executable, ("load source",), cancel=lambda: None, timeout=1.0)

    assert len(popen_calls) == 1
    assert len(_CountingSession.created) == 1
    session.shutdown()
    assert _CountingSession.created[0].closed


def test_timeout_and_cancel_destroy_pipe_session_and_release_workspace(monkeypatch, tmp_path):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"one")
    monkeypatch.setattr(session, "_POLL_INTERVAL_SECONDS", 0.001)

    pair, process, _calls, jobs, removed = _install_pipe(monkeypatch, tmp_path)
    pair.on_write = lambda _data: None

    with pytest.raises(TimeoutError, match="exceeded"):
        session.run(executable, ("load source",), cancel=lambda: None, timeout=0.02)
    assert jobs[0].terminated and jobs[0].closed
    assert process.waited
    assert len(removed) == 1

    cancel_pair = _PipePair(b"ready\n")
    cancel_process = _FakeProcess(cancel_pair)
    cancel_job = _FakeJob(cancel_process)
    cancelled = threading.Event()
    cancel_pair.on_write = lambda _data: cancelled.set()
    monkeypatch.setattr(session.subprocess, "Popen", lambda *args, **options: cancel_process)
    monkeypatch.setattr(session, "_bind_job", lambda process: cancel_job)
    monkeypatch.setattr(session.os, "read", cancel_pair.read)
    monkeypatch.setattr(session.os, "write", cancel_pair.write)
    monkeypatch.setattr(session.os, "close", cancel_pair.close)
    monkeypatch.setattr(session.tempfile, "mkdtemp", lambda prefix: tempfile.mkdtemp(prefix=prefix, dir=tmp_path))

    def cancel() -> None:
        if cancelled.is_set():
            raise _Cancelled("stop")

    with pytest.raises(_Cancelled, match="stop"):
        session.run(executable, ("load source",), cancel=cancel, timeout=1.0)
    assert cancel_job.terminated and cancel_job.closed
    assert cancel_process.waited
    assert not list(tmp_path.glob("siril-session-*"))


def test_eof_reports_exit_code_without_path_and_reaps_without_job(monkeypatch, tmp_path):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"one")
    pair, process, _calls, _jobs, removed = _install_pipe(monkeypatch, tmp_path, use_job=False)

    def exit_on_write(_data: bytes) -> None:
        process.returncode = 7
        pair.close_output()

    pair.on_write = exit_on_write
    with pytest.raises(RuntimeError, match="exit code 7") as error:
        session.run(executable, ("load C:/private/image.fits",), cancel=lambda: None, timeout=1.0)
    assert "C:/" not in str(error.value)
    assert not process.killed and process.waited
    assert len(removed) == 1


def test_startup_waits_through_logs_and_blank_lines_for_ready(monkeypatch, tmp_path):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"one")
    pair, process, popen_calls, jobs, removed = _install_pipe(
        monkeypatch,
        tmp_path,
        initial=b"log: loading profile\n\n   \nprogress 10%\nready\n",
    )
    pair.on_write = _respond_success(pair)

    session.run(executable, ("ping",), cancel=lambda: None, timeout=1.0)
    session.shutdown()

    assert len(popen_calls) == 1
    assert jobs[0].terminated and jobs[0].closed
    assert process.waited and len(removed) == 1


@pytest.mark.parametrize(
    ("initial", "message"),
    [
        (b"log: booting\n\nstatus: error startup\n", "error before ready"),
        (b"log: booting\nstatus: completed startup\n", "unexpected status before ready"),
        (b"status:\n", "unexpected status before ready"),
    ],
)
def test_startup_fails_immediately_on_protocol_error_or_unknown_status(
    monkeypatch,
    tmp_path,
    initial,
    message,
):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"one")
    _pair, process, _calls, jobs, removed = _install_pipe(monkeypatch, tmp_path, initial=initial)

    with pytest.raises(RuntimeError, match=message):
        session.run(executable, ("load source",), cancel=lambda: None, timeout=1.0)

    assert session._session is None
    assert jobs[0].terminated and jobs[0].closed
    assert process.waited and len(removed) == 1


class _CountingSession:
    created: list["_CountingSession"] = []
    fail_next = False

    def __init__(self, executable: Path, identity, workdir: Path) -> None:
        self.executable = executable
        self.identity = identity
        self.workdir = workdir
        self.calls: list[tuple[str, ...]] = []
        self.closed = False
        self.alive = True
        self.created.append(self)

    def start(self, **_options) -> None:
        pass

    def matches(self, executable: Path, identity) -> bool:
        return self.executable == executable and self.identity == identity

    def is_alive(self) -> bool:
        return self.alive

    def run(self, commands: tuple[str, ...], **_options) -> None:
        if type(self).fail_next:
            type(self).fail_next = False
            raise RuntimeError("failed")
        self.calls.append(commands)

    def close(self) -> None:
        self.closed = True
        self.alive = False
        shutil.rmtree(self.workdir, ignore_errors=True)


def _install_counting_session(monkeypatch, tmp_path: Path) -> None:
    _CountingSession.created = []
    _CountingSession.fail_next = False
    tempfile_module = tempfile
    monkeypatch.setattr(session, "_PipeSession", _CountingSession)
    monkeypatch.setattr(
        session,
        "tempfile",
        types.SimpleNamespace(mkdtemp=lambda prefix: tempfile_module.mkdtemp(prefix=prefix, dir=tmp_path)),
    )


def test_reuses_across_instances_and_rebuilds_on_file_exit_or_error_change(monkeypatch, tmp_path):
    _install_counting_session(monkeypatch, tmp_path)
    first = tmp_path / "first-siril-cli.exe"
    second = tmp_path / "second-siril-cli.exe"
    first.write_bytes(b"one")
    second.write_bytes(b"two")

    session.run(first, ("ping",), cancel=lambda: None, timeout=1.0)
    session.run(first, ("close",), cancel=lambda: None, timeout=1.0)
    assert len(_CountingSession.created) == 1
    assert _CountingSession.created[0].calls == [("ping",), ("close",)]

    first.write_bytes(b"changed executable")
    session.run(first, ("ping",), cancel=lambda: None, timeout=1.0)
    assert len(_CountingSession.created) == 2
    assert _CountingSession.created[0].closed

    session.run(second, ("ping",), cancel=lambda: None, timeout=1.0)
    assert len(_CountingSession.created) == 3
    assert _CountingSession.created[1].closed

    _CountingSession.created[-1].alive = False
    session.run(second, ("ping",), cancel=lambda: None, timeout=1.0)
    assert len(_CountingSession.created) == 4
    assert _CountingSession.created[2].closed

    _CountingSession.fail_next = True
    with pytest.raises(RuntimeError, match="failed"):
        session.run(second, ("ping",), cancel=lambda: None, timeout=1.0)
    assert session._session is None
    assert _CountingSession.created[-1].closed

    session.run(second, ("ping",), cancel=lambda: None, timeout=1.0)
    assert len(_CountingSession.created) == 5
    session.shutdown()
    session.shutdown()
    assert _CountingSession.created[-1].closed


def test_lock_wait_is_serial_and_cancellable_and_times_out(monkeypatch, tmp_path):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"one")
    _install_counting_session(monkeypatch, tmp_path)
    monkeypatch.setattr(session, "_POLL_INTERVAL_SECONDS", 0.001)
    entered = threading.Event()
    release = threading.Event()
    original_run = _CountingSession.run

    def blocking_run(self, commands, **options):
        if commands == ("first",):
            entered.set()
            assert release.wait(2.0)
        return original_run(self, commands, **options)

    monkeypatch.setattr(_CountingSession, "run", blocking_run)
    result: list[BaseException] = []

    def first_run() -> None:
        try:
            session.run(executable, ("first",), cancel=lambda: None, timeout=2.0)
        except BaseException as exc:  # pragma: no cover - diagnostic guard
            result.append(exc)

    worker = threading.Thread(target=first_run)
    worker.start()
    assert entered.wait(1.0)

    def cancel() -> None:
        raise _Cancelled("waiting")

    with pytest.raises(_Cancelled, match="waiting"):
        session.run(executable, ("second",), cancel=cancel, timeout=1.0)

    started = time.monotonic()
    with pytest.raises(TimeoutError, match="exceeded"):
        session.run(executable, ("second",), cancel=lambda: None, timeout=0.03)
    assert time.monotonic() - started < 0.5

    release.set()
    worker.join(2.0)
    assert not worker.is_alive()
    assert result == []
    assert len(_CountingSession.created) == 1
    assert _CountingSession.created[0].calls == [("first",)]


@pytest.mark.parametrize(
    ("commands", "cancel", "timeout", "error"),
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
def test_invalid_input_is_rejected_before_spawn(monkeypatch, tmp_path, commands, cancel, timeout, error):
    executable = tmp_path / "siril-cli.exe"
    executable.write_bytes(b"one")
    monkeypatch.setattr(session.subprocess, "Popen", lambda *args, **options: pytest.fail("spawned"))

    with pytest.raises(error):
        session.run(executable, commands, cancel=cancel, timeout=timeout)


def test_atexit_registers_shutdown(monkeypatch):
    calls: list[object] = []
    with monkeypatch.context() as patch:
        patch.setattr(session.atexit, "register", calls.append)
        reloaded = importlib.reload(session)
        assert calls == [reloaded.shutdown]
    importlib.reload(session)
