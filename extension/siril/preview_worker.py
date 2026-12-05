"""Internal AutoStretch worker launched inside Siril's Python environment."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import lru_cache
import json
from multiprocessing.connection import Listener
from multiprocessing.shared_memory import SharedMemory
import os
from pathlib import Path
from time import perf_counter


def send(connection, message):
    connection.send_bytes(json.dumps(message).encode("utf-8"))


@lru_cache(maxsize=1)
def unsigned16_display_table():
    import numpy as np

    # 65535 / 255 = 257. An integer sample cannot land on a rounding tie.
    return ((np.arange(65536, dtype=np.uint32) + 128) // 257).astype(np.uint8)


def write_display(bridge, task, pool):
    import numpy as np

    chan, height, width = task["shape"]
    region_rows = task["strip_rows"]
    pending = deque()
    extract_seconds = 0
    invalid = False
    started = perf_counter()
    lookup = unsigned16_display_table() if task.get("unsigned16") else None
    expected_dtype = np.uint16 if lookup is not None else np.float32

    def quantize(pixels, output):
        if lookup is not None:
            output[...] = lookup[pixels]
            return False
        found = False
        for offset in range(0, output.shape[-2], 32):
            rows = slice(offset, offset + 32)
            values = pixels[..., rows, :].astype(np.float64)
            bad = ~np.isfinite(values)
            if bad.any():
                found = True
                values[bad] = 0
            np.clip(values, 0, 1, out=values)
            values *= 255
            np.rint(values, out=values)
            output[..., rows, :] = values
        return found

    with closing(SharedMemory(name=task["pixels"])) as mapping:
        required = chan * height * width
        if mapping.size < required:
            raise ValueError("Display mapping is truncated")
        output = np.ndarray((chan, height, width), dtype=np.uint8, buffer=mapping.buf)
        rows_top_down = output[..., ::-1, :] if task.get("bottom_up") else output
        try:
            for first in range(0, height, region_rows):
                if len(pending) == 3:
                    invalid = pending.popleft().result() or invalid
                rows = min(region_rows, height - first)
                mark = perf_counter()
                pixels = bridge.get_image_pixeldata([0, height - first - rows, width, rows])
                extract_seconds += perf_counter() - mark
                if pixels.dtype != expected_dtype or pixels.size != chan * rows * width:
                    raise ValueError("Unexpected Siril region dimensions or format")
                pending.append(pool.submit(quantize, pixels.reshape((chan, rows, width)),
                                           rows_top_down[..., first:first + rows, :]))
            while pending:
                invalid = pending.popleft().result() or invalid
        finally:
            # Join before closing the memory mapping, including on a failed Siril read.
            while pending:
                pending.popleft().exception()
            del rows_top_down, output
    return {"extract_ms": extract_seconds * 1000, "extract_quantize_ms": (perf_counter() - started) * 1000,
            "has_invalid": invalid}


def main():
    from sirilpy import SirilInterface

    address = os.environ["ASTROPHOTO_PREVIEW_PIPE"]
    authkey = bytes.fromhex(os.environ["ASTROPHOTO_PREVIEW_AUTH"])
    bridge = SirilInterface()
    bridge.connect()
    try:
        threads = int(os.environ["ASTROPHOTO_PREVIEW_THREADS"])
        bridge.cmd("setcpu", str(threads))
        with Listener(address, family="AF_PIPE", authkey=authkey) as listener:
            Path("preview-worker.ready").touch(exist_ok=False)
            with listener.accept() as connection, ThreadPoolExecutor(max_workers=3) as pool:
                send(connection, {"ready": True})
                while True:
                    try:
                        task = json.loads(connection.recv_bytes(16384))
                    except EOFError:
                        return
                    try:
                        mode = task["mode"]
                        started = perf_counter()
                        if mode == "display":
                            requested_threads = task.get("threads") or threads
                            if requested_threads != threads:
                                bridge.cmd("setcpu", str(requested_threads))
                                threads = requested_threads
                            bridge.cmd("load", task["source"])
                            bridge.cmd("set32bits")
                            loaded = perf_counter()
                            shadows, target, linked = task["params"]
                            args = ["-linked"] if linked else []
                            bridge.cmd("autostretch", *args, format(shadows, ".17g"), format(target, ".17g"))
                            stretched = perf_counter()
                            result = write_display(bridge, task, pool)
                            send(connection, {**result, "load_ms": (loaded - started) * 1000,
                                              "stretch_ms": (stretched - loaded) * 1000})
                        elif mode == "save":
                            bridge.cmd("save", task["output"])
                            bridge.cmd("close")
                            send(connection, {"save_ms": (perf_counter() - started) * 1000})
                        else:
                            raise ValueError("Unknown preview operation")
                    except Exception as exc:
                        send(connection, {"error": f"{type(exc).__name__}: {exc}"})
    finally:
        bridge.disconnect()


if __name__ == "__main__":
    main()
