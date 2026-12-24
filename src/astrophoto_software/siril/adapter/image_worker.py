"""Fixed Siril-side worker. Executed exclusively by Siril's pyscript command."""

import json
import os
import sys
from multiprocessing.connection import Listener
from time import perf_counter_ns as clock

import sirilpy


def process(siril, seq, request):
    """Load XISF, optionally stretch and save a Float32 TIFF for this request."""
    number, shadows, background, linked = request
    if number != seq:
        raise ValueError("Invalid job")
    if type(linked) is not bool or not -10 <= shadows <= 10 or (background is not None and not 0 <= background <= 1):
        raise ValueError("Invalid stretch parameters")
    times = [clock()]
    siril.cmd("load", "input.xisf")
    times.append(clock())
    if background is not None:
        flags = ["-linked"] if linked else []
        siril.cmd("autostretch", *flags, repr(shadows), repr(background))
    times.append(clock())
    siril.cmd("savetif32", f"result{seq}")
    times.append(clock())
    return times


def main():
    """Serve ordered requests from the bridge for this Siril process."""
    token = sys.argv[1]
    key = bytes.fromhex(os.environ.pop("ASTROPHOTO_WORKER_KEY"))
    siril = sirilpy.SirilInterface()
    siril.connect()
    try:
        if not siril.is_image_loaded():
            raise RuntimeError("Missing initial image")
        with Listener(r"\\.\pipe\astro-" + token, authkey=key) as listener, listener.accept() as pipe:
            pipe.send_bytes(json.dumps([os.getpid(), sys.executable, sys.base_prefix, sirilpy.__file__]).encode())
            seq = 0
            while True:
                request = json.loads(pipe.recv_bytes(1024))
                seq += 1
                try:
                    times = process(siril, seq, request)
                except Exception as exc:
                    pipe.send_bytes(json.dumps([seq, type(exc).__name__]).encode())
                    raise
                pipe.send_bytes(json.dumps([seq, times]).encode())
    finally:
        siril.disconnect()


if __name__ == "__main__":
    main()
