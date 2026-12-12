"""Own the native Siril command stream used by Windows AutoStretch previews."""

import logging
import os
import subprocess
import time
from collections import deque
from contextlib import ExitStack
from pathlib import Path
from queue import Empty, Queue
from threading import Lock, Thread
from urllib.parse import quote
from uuid import uuid4

from ._dependencies import errors, paths
from .command_table import VERSION
from .cli import FAILED_LINE, SirilTemporaryDirectory, cli_environment

logger = logging.getLogger(__name__)


class ResidentPreview:
    def __init__(self, root):
        self.root = root
        self._lock = Lock()
        self._process = None
        self._identity = None
        self._resources = ExitStack()
        self.threads = min(8, max(1, (getattr(os, "process_cpu_count", os.cpu_count)() or 1) // 2))

    def _start(self, cli, identity, checkpoint):
        with ExitStack() as resources:
            directory = Path(resources.enter_context(SirilTemporaryDirectory(
                dir=paths.checked_path(self.root / "runtime"), prefix="siril-preview-",
            )))
            configuration = directory / "siril.config"
            configuration.touch()
            checkpoint()
            environment = cli_environment()
            if os.name == "nt":
                # The isolated command worker needs no desktop IPC. An explicit address
                # keeps GLib from launching a session bus for this worker.
                address = "unix:path=" + quote((directory / "unused-session-bus").as_posix(), safe="/")
                environment.setdefault("DBUS_SESSION_BUS_ADDRESS", address)
            try:
                process = subprocess.Popen(
                    [str(cli), "--offline", "--initfile", str(configuration), "-d", str(directory), "-s", "-"],
                    cwd=directory, env=environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, bufsize=0, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError as exc:
                raise errors.StorageError("SIRIL_EXECUTABLE_INVALID") from exc
            self._process = process
            self._resources = resources.pop_all()
            self._identity = identity
            self._messages = Queue()
            Thread(target=self._read, args=(process.stdout, self._messages), daemon=True,
                   name="astrophoto-siril-preview-log").start()

    @staticmethod
    def _read(stdout, messages):
        try:
            pending = b""
            while chunk := stdout.read(8192):
                *lines, pending = (pending + chunk).split(b"\n")
                for line in lines:
                    messages.put(line.decode("utf-8", errors="replace").rstrip())
        except (OSError, ValueError) as exc:
            messages.put(exc)
        finally:
            messages.put(None)

    @staticmethod
    def _stop(process):
        if process.poll() is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        process.wait(timeout=5)
        process.stdin.close()
        process.stdout.close()

    def _close(self):
        self._identity = None
        if self._process is not None:
            self._stop(self._process)
        self._process = None
        self._resources.close()

    def close(self):
        with self._lock:
            self._close()

    def run(self, configuration, commands, checkpoint, *, timeout=None):
        while not self._lock.acquire(timeout=.05):
            checkpoint()
        try:
            checkpoint()
            try:
                cli = Path(configuration["path"])
                identity = cli, tuple(configuration["fingerprint"])
                if self._identity != identity or self._process.poll() is not None:
                    self._close()
                    self._start(cli, identity, checkpoint)
                    commands = (f"requires {VERSION}", *commands)
                self._run(commands, checkpoint, timeout)
            except BaseException:
                try:
                    self._close()
                except Exception:
                    logger.exception("Could not stop resident Siril after preview failure")
                raise
        finally:
            self._lock.release()

    def _run(self, commands, checkpoint, timeout):
        checkpoint()
        marker = f"# astrophoto-preview-{uuid4().hex}"
        try:
            pending = memoryview(("\n".join((*commands, marker, ""))).encode("utf-8"))
            while pending:
                sent = self._process.stdin.write(pending)
                if not sent:
                    raise BrokenPipeError("Siril did not accept the command batch")
                pending = pending[sent:]
        except OSError as exc:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril closed its input stream") from exc
        deadline = None if timeout is None else time.monotonic() + timeout
        next_check = time.monotonic()
        log = deque(maxlen=20)
        while True:
            now = time.monotonic()
            if now >= next_check:
                checkpoint()
                next_check = now + .05
            if deadline is not None and now >= deadline:
                raise errors.StorageError("SIRIL_RUN_TIMEOUT")
            try:
                line = self._messages.get(timeout=.05)
            except Empty:
                continue
            if line is None or isinstance(line, Exception):
                raise errors.StorageError("SIRIL_RUN_FAILED", "Siril reported an error while running this step.")
            if line == f"log: {marker}":
                checkpoint()
                return
            log.append(line)
            if FAILED_LINE.search(line):
                raise errors.StorageError("SIRIL_RUN_FAILED", "Siril reported an error while running this step.")
