"""Run AutoStretch and obtain display pixels before saving the candidate FITS."""

import json
import logging
import os
import secrets
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import ExitStack, closing, contextmanager
from io import BytesIO
from multiprocessing.connection import Client
from multiprocessing.shared_memory import SharedMemory
from pathlib import Path
from threading import Event, Lock
from time import monotonic, sleep
from urllib.parse import quote as escape_address

from ._dependencies import errors, fits
from .command_table import VERSION
from .process_tree import run_process_tree
from .session import quote
from .cli import SirilTemporaryDirectory, cli_environment

MESSAGE_LIMIT = 16384
MIB = 1024 ** 2
MIN_REUSABLE_DISPLAY_BYTES = 32 * MIB
MAX_REUSABLE_DISPLAY_BYTES = 128 * MIB
logger = logging.getLogger(__name__)


def python_preview_environment(directory):
    """Use a prepared Siril Python runtime without importing host site-packages."""
    if os.name != "nt":
        return None
    environment = cli_environment(directory)
    profile = environment.get("XDG_DATA_HOME") or environment.get("LOCALAPPDATA")
    if not profile:
        return None
    venv = Path(profile) / "siril" / "venv"
    site = venv / "Lib" / "site-packages"
    if not (venv / "Scripts" / "python.exe").is_file() or not all(
        (site / package).is_dir() for package in ("sirilpy", "numpy", "packaging", "requests", "win32")
    ):
        return None
    for name in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
        environment.pop(name, None)
    environment.update(PIP_NO_INDEX="1", PIP_NO_DEPS="1", PIP_DISABLE_PIP_VERSION_CHECK="1", PYTHONNOUSERSITE="1")
    address = "unix:path=" + escape_address((directory / "unused-session-bus").as_posix(), safe="/")
    environment.setdefault("DBUS_SESSION_BUS_ADDRESS", address)
    return environment


class MemoryPreviewUnavailable(RuntimeError):
    """The current Siril installation could not start the optional memory worker."""


class SirilMemoryPreview:
    """Own one private connection. The preview service serializes its requests."""

    def __init__(self, cli, directory, environment, threads, resources, checkpoint):
        self._abort = Event()
        self._connection = None
        self._display_buffer = None
        self.pending = False
        self._log = directory / "siril-memory.log"
        executor = resources.enter_context(ThreadPoolExecutor(max_workers=1, thread_name_prefix="astrophoto-siril-memory"))
        address = r"\\.\pipe\AstroPhotoPreview-" + secrets.token_hex(16)
        key = secrets.token_bytes(32)
        environment = {**environment, "ASTROPHOTO_PREVIEW_PIPE": address, "ASTROPHOTO_PREVIEW_AUTH": key.hex(),
                       "ASTROPHOTO_PREVIEW_THREADS": str(threads)}
        configuration = directory / "siril.config"
        configuration.touch()
        script = directory / "preview-worker.ssf"
        worker = Path(__file__).with_name("preview_worker.py")
        script.write_text(f"requires {VERSION}\npyscript {quote(worker.as_posix())}\n", encoding="utf-8")

        def run():
            with self._log.open("wb") as log:
                return run_process_tree(
                    [str(cli), "--offline", "--initfile", str(configuration), "-d", str(directory), "-s", str(script)],
                    cwd=directory, env=environment, log=log, checkpoint=self._process_checkpoint, kill_on_close=True,
                )

        self._process = executor.submit(run)
        resources.callback(self.close)
        deadline = monotonic() + 15
        while not (directory / "preview-worker.ready").exists():
            checkpoint()
            if not self.running or monotonic() >= deadline:
                raise MemoryPreviewUnavailable(self._diagnostic())
            sleep(.01)
        try:
            self._connection = Client(address, family="AF_PIPE", authkey=key)
            if self._receive(checkpoint, 5) != {"ready": True}:
                raise MemoryPreviewUnavailable("Invalid Siril memory worker handshake")
        except (OSError, EOFError) as exc:
            raise MemoryPreviewUnavailable(self._diagnostic()) from exc

    @property
    def running(self):
        return not self._process.done()

    def _diagnostic(self):
        if not self._log.exists():
            return "Siril memory worker did not start"
        with self._log.open("rb") as log:
            length = log.seek(0, os.SEEK_END)
            log.seek(max(0, length - 4000))
            return log.read().decode("utf-8", errors="replace")

    def _process_checkpoint(self):
        if self._abort.is_set():
            raise InterruptedError("Siril memory worker interrupted")

    def _receive(self, checkpoint, timeout):
        deadline = monotonic() + timeout
        while not self._connection.poll(.01):
            checkpoint()
            if not self.running:
                raise errors.StorageError("SIRIL_RUN_FAILED", self._diagnostic())
            if monotonic() >= deadline:
                raise errors.StorageError("SIRIL_RUN_TIMEOUT")
        checkpoint()
        result = json.loads(self._connection.recv_bytes(MESSAGE_LIMIT))
        self.pending = False
        if not isinstance(result, dict):
            raise errors.StorageError("SIRIL_OUTPUT_INVALID")
        if "error" in result:
            raise errors.StorageError("SIRIL_RUN_FAILED", str(result["error"]))
        return result

    def _send(self, payload, checkpoint):
        checkpoint()
        encoded = json.dumps(payload, allow_nan=False).encode("utf-8")
        if len(encoded) > MESSAGE_LIMIT:
            raise errors.StorageError("INVALID_STORAGE_PATH")
        try:
            self.pending = True
            self._connection.send_bytes(encoded)
        except (OSError, EOFError, ValueError) as exc:
            raise errors.StorageError("SIRIL_RUN_FAILED", self._diagnostic()) from exc

    def _request(self, payload, checkpoint):
        self._send(payload, checkpoint)
        return self.finish(checkpoint)

    def finish(self, checkpoint):
        try:
            return self._receive(checkpoint, 30)
        except (OSError, EOFError, ValueError) as exc:
            raise errors.StorageError("SIRIL_RUN_FAILED", self._diagnostic()) from exc

    def _release_display_buffer(self):
        if self._display_buffer is not None:
            self._display_buffer.close()
            self._display_buffer = None

    @contextmanager
    def _display_mapping(self, size):
        if not MIN_REUSABLE_DISPLAY_BYTES <= size <= MAX_REUSABLE_DISPLAY_BYTES:
            self._release_display_buffer()
            with closing(SharedMemory(create=True, size=size)) as mapping:
                yield mapping
            return
        if self._display_buffer is None or self._display_buffer.size != size:
            self._release_display_buffer()
            self._display_buffer = SharedMemory(create=True, size=size)
        yield self._display_buffer

    @contextmanager
    def display(self, path, shape, params, checkpoint, *, threads=None, bottom_up=False, unsigned16=False):
        channels, height, width = shape
        source = path.as_posix()
        if any(ord(char) < 32 or ord(char) == 127 for char in source):
            raise errors.StorageError("INVALID_STORAGE_PATH")
        with self._display_mapping(channels * height * width) as mapping:
            result = self._request({
                "mode": "display", "source": source, "shape": shape, "pixels": mapping.name,
                "strip_rows": 128 if width >= 2000 else 32,
                "threads": threads,
                "bottom_up": bottom_up,
                "unsigned16": unsigned16,
                "params": [params["shadowsclip"], params["targetbg"], params["linked"]],
            }, checkpoint)
            if type(result.get("has_invalid")) is not bool:
                raise errors.StorageError("SIRIL_OUTPUT_INVALID")
            yield mapping, result["has_invalid"]

    def start_save(self, output, checkpoint):
        self._send({"mode": "save", "output": output.with_suffix("").as_posix()}, checkpoint)

    def interrupt(self):
        self._abort.set()

    def close(self):
        self._release_display_buffer()
        if self._connection is not None:
            self._connection.close()
            self._connection = None
        try:
            self._process.result(timeout=15 if self._abort.is_set() else .25)
        except InterruptedError:
            pass
        except TimeoutError:
            self.interrupt()
            try:
                self._process.result(timeout=15)
            except InterruptedError:
                pass


class MemoryPreviewService:
    """Prepare the optional actor off the cold-preview path and own its lifetime."""

    def __init__(self, root):
        self._root = root
        available = getattr(os, "process_cpu_count", os.cpu_count)() or 1
        self._thread_budget = max(1, available // 2)
        self._startup = ThreadPoolExecutor(max_workers=1, thread_name_prefix="astrophoto-siril-start")
        self._stop = Event()
        self._state = Lock()
        self._use = Lock()
        self._key = None
        self._future = None
        self._resources = ExitStack()

    def threads_for_frame(self, width, height):
        maximum = 12 if width * height >= 4 * 1024 ** 2 else 8
        return min(maximum, self._thread_budget)

    @staticmethod
    def _identity(config):
        return config["path"], tuple(config["fingerprint"])

    def _start(self, config):
        with self._use, ExitStack() as resources:
            self._resources.close()
            directory = Path(resources.enter_context(SirilTemporaryDirectory(
                dir=self._root / "runtime", prefix="siril-memory-preview-",
            )))
            environment = python_preview_environment(directory)
            if environment is None or self._stop.is_set():
                return None

            def checkpoint():
                if self._stop.is_set():
                    raise InterruptedError("Siril memory worker startup cancelled")

            try:
                worker = SirilMemoryPreview(
                    Path(config["path"]), directory, environment, self.threads_for_frame(1, 1), resources, checkpoint,
                )
            except (MemoryPreviewUnavailable, OSError, errors.StorageError) as exc:
                if not self._stop.is_set():
                    logger.warning("Could not start the optional Siril memory preview worker: %s", exc)
                return None
            self._resources = resources.pop_all()
            return worker

    def prepare(self, config):
        key = self._identity(config)
        with self._state:
            if self._stop.is_set():
                return
            if self._key == key:
                # A prepared worker that subsequently exited can be replaced.
                # Keep a failed or unavailable startup from being retried on every click.
                future = self._future
                if not future.done() or future.cancelled() or future.exception() is not None:
                    return
                worker = future.result()
                if worker is None or worker.running:
                    return
            self._key = key
            self._future = self._startup.submit(self._start, config)

    @contextmanager
    def available(self, config, checkpoint):
        with self._state:
            future = self._future if self._key == self._identity(config) else None
        if future is None or not future.done() or future.cancelled() or future.exception() is not None:
            yield None
            return
        worker = future.result()
        if worker is None:
            yield None
            return
        while not self._use.acquire(timeout=.05):
            checkpoint()
        try:
            checkpoint()
            with self._state:
                ready = self._future is future and worker.running and not self._stop.is_set()
            yield worker if ready else None
        except BaseException:
            if worker.pending and worker.running:
                worker.interrupt()
                self._resources.close()
            raise
        finally:
            self._use.release()

    def close(self):
        self._stop.set()
        self._startup.shutdown(cancel_futures=True)
        with self._use:
            self._resources.close()


def memory_preview_png(mapping, shape, longest_edge, channel_executor):
    """Resize pre-quantized planes with the same filter as the FITS preview."""
    import numpy as np
    from PIL import Image

    data = np.ndarray(shape, dtype=np.uint8, buffer=mapping.buf)
    size = fits.preview_dimensions(shape[2], shape[1], longest_edge)

    def prepare(plane):
        image = Image.fromarray(plane)
        return image if image.size == size else image.resize(size, Image.Resampling.BILINEAR)

    tasks = [channel_executor.submit(prepare, plane) for plane in data]
    wait(tasks)
    planes = []
    try:
        while tasks:
            planes.append(tasks.pop().result())
    finally:
        tasks.clear()
    result = planes[0] if shape[0] == 1 else Image.merge("RGB", planes[::-1])
    stream = BytesIO()
    result.save(stream, "PNG", compress_level=1 if size[0] * size[1] > 1024 ** 2 else 0)
    return stream.getvalue()
