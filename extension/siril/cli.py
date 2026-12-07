"""Verify and execute the configured Siril CLI with bounded process ownership."""

import logging
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from ._dependencies import errors, manager, paths
from .command_table import VERSION

logger = logging.getLogger(__name__)
CLI_NAMES = {"siril-cli", "siril-cli.exe", f"siril-{VERSION}-x86_64.appimage", f"siril-{VERSION}-aarch64.appimage"}
FAILED_LINE = re.compile(r"(?im)(?:^|log:\s*)(?:error\b|script execution failed|command execution failed)")


class SirilTemporaryDirectory(tempfile.TemporaryDirectory):
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        except Exception:
            if exc_value is None:
                raise
            logger.exception("Could not clean up Siril temporary directory after failure")
            return False

    def cleanup(self):
        # Windows can briefly keep Siril's working directory open after the CLI exits.
        return paths.retry_windows_file_operation(super().cleanup, winerrors=(32,))


def executable(value):
    if not isinstance(value, str) or not value or len(value) > 4096 or "\x00" in value:
        raise errors.StorageError("SIRIL_EXECUTABLE_INVALID")
    path = Path(value)
    if not path.is_absolute():
        raise errors.StorageError("SIRIL_EXECUTABLE_INVALID")
    if path.name.lower() in {"siril", "siril.exe"}:
        raise errors.StorageError("SIRIL_GUI_ONLY" if path.is_file() else "SIRIL_NOT_FOUND")
    if path.name.lower() not in CLI_NAMES:
        raise errors.StorageError("SIRIL_EXECUTABLE_INVALID")
    try:
        path = paths.checked_path(path)
        info = manager.source_stat(path)
        with path.open("rb") as stream:
            signature = stream.read(4)
        accepted = (signature[:2] == b"MZ" if os.name == "nt" else signature in {
            b"\x7fELF", b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xcf",
            b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf",
        })
        if not accepted or not os.access(path, os.X_OK):
            raise errors.StorageError("SIRIL_EXECUTABLE_INVALID")
    except errors.StorageError as exc:
        if exc.code == "SOURCE_NOT_FOUND":
            raise errors.StorageError("SIRIL_NOT_FOUND") from exc
        if exc.code != "SIRIL_EXECUTABLE_INVALID":
            raise errors.StorageError("SIRIL_EXECUTABLE_INVALID") from exc
        raise
    except OSError as exc:
        raise errors.StorageError("SIRIL_EXECUTABLE_INVALID") from exc
    return path, manager.fingerprint(info)


def cli_environment(temporary_directory=None):
    environment = {**os.environ, "LC_ALL": "C", "LANG": "C"}
    if temporary_directory is not None:
        environment.update({name: str(temporary_directory) for name in ("TMP", "TEMP", "TMPDIR")})
    if os.name == "nt":
        # An MSYS2 parent shell prevents the native Siril CLI from initializing Python.
        environment.pop("MSYSTEM", None)
        environment.pop("MSYS", None)
    return environment


def run_cli(path, args, directory, checkpoint, *, timeout=None, log_directory=None, accepted_returncodes=(0,), temporary_directory=None, manage_process_tree=False):
    deadline = None if timeout is None else time.monotonic() + timeout
    checkpoint()
    environment = cli_environment(temporary_directory)
    with tempfile.TemporaryFile(dir=log_directory or directory) as log:
        if manage_process_tree:
            from .process_tree import run_process_tree
            try:
                returncode = run_process_tree([str(path), *args], cwd=directory, env=environment,
                                              log=log, checkpoint=checkpoint, timeout=timeout)
            except TimeoutError as exc:
                raise errors.StorageError("SIRIL_RUN_TIMEOUT", str(exc)) from exc
            except OSError as exc:
                raise errors.StorageError("SIRIL_EXECUTABLE_INVALID") from exc
            if returncode not in accepted_returncodes:
                log.seek(0)
                output = log.read().decode("utf-8", errors="replace")
                raise errors.StorageError("SIRIL_RUN_FAILED", f"Siril exited with code {returncode}",
                                          details={"log_tail": output[-3000:]})
            log.seek(0)
            return log.read().decode("utf-8", errors="replace")
        try:
            process = subprocess.Popen(
                [str(path), *args], cwd=directory, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                env=environment,
            )
        except OSError as exc:
            raise errors.StorageError("SIRIL_EXECUTABLE_INVALID") from exc
        try:
            while process.poll() is None:
                checkpoint()
                if deadline is not None and time.monotonic() >= deadline:
                    raise errors.StorageError("SIRIL_RUN_TIMEOUT")
                time.sleep(0.05)
            checkpoint()
        except BaseException:
            try:
                if process.poll() is None:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass  # The process exited between poll and kill.
                process.wait()
            except BaseException:
                logger.exception("Could not stop and reap Siril process after failure")
            raise
        else:
            process.wait()
        if process.returncode not in accepted_returncodes:
            log.seek(0)
            output = log.read().decode("utf-8", errors="replace")
            raise errors.StorageError("SIRIL_RUN_FAILED", f"Siril exited with code {process.returncode}",
                                      details={"log_tail": output[-3000:]})
        log.seek(0)
        return log.read().decode("utf-8", errors="replace")
