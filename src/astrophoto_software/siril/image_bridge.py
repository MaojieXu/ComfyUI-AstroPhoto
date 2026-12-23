"""Serial full-resolution IMAGE exchange with a dedicated Siril process."""

import atexit
import json
import secrets
import os
import mmap
import struct
import tempfile
import threading
import time
from collections.abc import Callable
from multiprocessing.connection import Client
from pathlib import Path
from time import perf_counter_ns as clock

import numpy as np
import tifffile
from astropy.io import fits

from . import session


_OFFSET = 4096


def _header(planes):
    channels, height, width = planes.shape
    space = "RGB" if channels == 3 else "Gray"
    xml = (
        f'<xisf version="1.0" xmlns="http://www.pixinsight.com/xisf">'
        f'<Image geometry="{width}:{height}:{channels}" sampleFormat="Float32" colorSpace="{space}" '
        f'pixelStorage="Planar" bounds="0:1" location="attachment:{_OFFSET}:{planes.nbytes}"/></xisf>'
    ).encode()
    return (b"XISF0100" + struct.pack("<II", len(xml), 0) + xml).ljust(_OFFSET, b"\0")


def _map_output(path, shape):
    """Detach the result from the CLI workspace while the tensor owns the mapping."""
    with tifffile.TiffFile(path) as tif:
        page = tif.pages[0]
        expected = shape[1:3] if shape[-1] == 1 else shape[1:]
        if len(tif.pages) != 1 or not page.is_memmappable or page.shape != expected or page.dtype != np.float32 or tif.byteorder != "<":
            raise ValueError("Expected native contiguous Float32 TIFF")
        offset = page.dataoffsets[0]
    # Windows keeps a mapped file alive even after its delete-on-close handle closes.
    # A fresh, private name outside the session lets cancellation close Siril immediately.
    if os.name == "nt":
        path = path.rename(path.parent.parent / f"astrophoto-{secrets.token_hex(16)}.tif")
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_TEMPORARY", 0))
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    try:
        if os.name != "nt":
            path.unlink()
        data = mmap.mmap(fd, 0, access=mmap.ACCESS_COPY)
    finally:
        os.close(fd)
    return np.ndarray(shape, dtype=np.float32, buffer=data, offset=offset)


class ImageBridge:
    def __init__(self):
        self.lock = threading.Lock()
        self.cli = None
        self.pipe = None
        self.trace = {}
        self._source_key = None

    def _prepare_input(self, path, pixels, source_key):
        # A published IMAGE is immutable for its generation. Untracked inputs are never reused.
        if source_key is not None and self._source_key == source_key:
            return True
        self._source_key = None
        path.unlink(missing_ok=True)
        planes = pixels[0].transpose(2, 0, 1)
        with path.open("xb") as stream:
            stream.write(_header(planes))
            np.ascontiguousarray(planes, dtype="<f4").tofile(stream)
        self._source_key = source_key
        return False

    def _close(self):
        self._source_key = None
        if self.pipe is not None:
            self.pipe.close()
            self.pipe = None
        if self.cli is not None:
            self.cli.close()
            self.cli = None

    def close(self):
        with self.lock:
            self._close()

    def _receive(self, check):
        while not self.pipe.poll(0.025):
            check()
            if not self.cli.is_alive():
                raise RuntimeError("Siril exited")
        return json.loads(self.pipe.recv_bytes(4096))

    def _start(self, program, check, options):
        self.token = secrets.token_hex(16)
        self.seq = 0
        root = Path(tempfile.mkdtemp(prefix="siril-session-"))
        self.cli = session._PipeSession(*program, root)
        self.cli.worker_key = secrets.token_bytes(32)
        self.cli.start(**options)
        self.trace["ready"] = clock()
        fits.writeto(root / "blank.fit", np.zeros((16, 16), np.float32))
        self.cli.run(("load blank.fit",), **options)
        self.trace["loaded"] = clock()
        worker = Path(__file__).with_name("image_worker.py").resolve().as_posix()
        self.cli._write_command(f'pyscript -async "{worker}" {self.token}', **options)
        while True:
            check()
            try:
                self.pipe = Client(r"\\.\pipe\astro-" + self.token, authkey=self.cli.worker_key)
                break
            except FileNotFoundError:
                if not self.cli.is_alive():
                    raise RuntimeError("Siril exited before worker startup") from None
                time.sleep(0.025)
        self.worker = self._receive(check)
        # After handshake all requests use the authenticated worker channel.
        self.cli._worker_active = True
        self.trace["connected"] = clock()

    def run(
        self,
        executable: Path,
        pixels: np.ndarray,
        *,
        shadowsclip: float,
        targetbg: float | None,
        linked: bool,
        cancel: Callable[[], None],
        source_key: object | None = None,
        timeout: float = 60,
    ) -> np.ndarray:
        """Return a private mapped BHWC array. None selects the diagnostic round trip."""
        if pixels.ndim != 4 or pixels.shape[0] != 1 or pixels.shape[-1] not in (1, 3) or pixels.dtype != np.float32 or not pixels.size:
            raise ValueError("Expected one Float32 gray or RGB image")
        timeout = session._finite_timeout(timeout)
        deadline = time.monotonic() + timeout
        options = dict(cancel=cancel, deadline=deadline, timeout=timeout)

        def check():
            return session._wait_remaining(cancel, deadline, timeout)

        start = clock()
        while not self.lock.acquire(timeout=min(0.025, check())):
            pass
        try:
            self.trace = {"start": start, "lock": clock()}
            program = session._executable_state(executable)
            if self.cli is None or not self.cli.matches(*program) or not self.cli.is_alive():
                self._close()
                self._start(program, check, options)
            self.seq += 1
            self.trace.update(pid=self.cli._process.pid, seq=self.seq, worker=self.worker, prepare=clock())
            path = self.cli.workdir / "input.xisf"
            self.trace["mapped"] = clock()
            self.trace["cache_hit"] = self._prepare_input(path, pixels, source_key)
            self.trace["input_bytes"] = _OFFSET + pixels.nbytes
            check()
            self.trace["send"] = clock()
            self.pipe.send_bytes(json.dumps([self.seq, float(shadowsclip), targetbg, linked], allow_nan=False).encode())
            number, times = self._receive(check)
            self.trace.update(received=clock(), stages=times)
            if number != self.seq or not isinstance(times, list):
                raise RuntimeError(f"Siril worker failed: {times}")
            path = self.cli.workdir / f"result{self.seq}.tif"
            self.trace["output_bytes"] = path.stat().st_size
            self.trace["map_start"] = clock()
            result = _map_output(path, pixels.shape)
            self.trace["map_end"] = clock()
            check()
            return result
        except BaseException:
            self._close()
            raise
        finally:
            self.trace["end"] = clock()
            self.lock.release()


bridge = ImageBridge()
atexit.register(bridge.close)
