"""Isolate scheduling, FITS readers and header inspection on generated files."""

import argparse
import json
import os
import random
import tempfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from time import perf_counter

import fitsio
import numpy as np
from astropy.io import fits
from media_import import memory


def read(path, buffered):
    if buffered:
        return fits.getdata(BytesIO(path.read_bytes()), memmap=False)
    return fitsio.read(str(path))


def write(path, payload):
    with path.open("xb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    return len(payload)


def convert(path, parallel):
    pixels = fitsio.read(str(path))
    with fitsio.FITS("mem://", "rw") as output:
        output.write(pixels)
        payload = output.read_raw()
    return write(path.with_suffix(".out"), payload) if parallel else payload


def inspect(path):
    with fits.open(path, memmap=True, lazy_load_hdus=False) as hdus:
        hdus.verify("exception")
        return hdus[0].shape


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--count", type=int, default=12)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.output.exists() or not __debug__ or min(args.count, args.runs) < 1:
        parser.error("Use assertions, positive sizes and a new report path")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(22)
    rows = []
    with tempfile.TemporaryDirectory(dir=args.output.parent.resolve()) as tmp:
        pixels = np.random.default_rng(22).integers(-32768, 32768, (4000, 6000), dtype=np.int16)
        paths = [Path(tmp) / f"{i}.fits" for i in range(args.count)]
        for path in paths:
            fits.writeto(path, pixels)
        for r in range(args.runs):
            modes = ["coordinator", "workers", "fitsio", "astropy_buffered", "probe1", "probe4"]
            rng.shuffle(modes)
            for mode in modes:
                stats = {"mode": mode, "trial": r, "count": len(paths)}
                with memory(stats):
                    start = perf_counter()
                    with ThreadPoolExecutor(max_workers=4) as pool:
                        if mode.startswith("probe"):
                            for _ in range(5):
                                assert all(
                                    s == pixels.shape for s in (map(inspect, paths) if mode == "probe1" else pool.map(inspect, paths))
                                )
                        elif mode in ("fitsio", "astropy_buffered"):
                            for path in paths:
                                arr = read(path, mode == "astropy_buffered")
                                assert np.array_equal(arr, pixels)
                                del arr
                        else:
                            lengths = []
                            jobs = []
                            for path in paths:
                                jobs.append((path, pool.submit(convert, path, mode == "workers")))
                                if len(jobs) >= 4:
                                    p, f = jobs.pop(0)
                                    lengths.append(f.result() if mode == "workers" else write(p.with_suffix(".out"), f.result()))
                            for p, f in jobs:
                                lengths.append(f.result() if mode == "workers" else write(p.with_suffix(".out"), f.result()))
                    stats["seconds"] = perf_counter() - start
                if mode in ("workers", "coordinator"):
                    for p, length in zip(paths, lengths, strict=True):
                        q = p.with_suffix(".out")
                        assert q.stat().st_size == length
                        assert np.array_equal(fits.getdata(q), pixels)
                        q.unlink()
                print(mode, stats["seconds"], flush=True)
                rows.append(stats)
                args.output.write_text(json.dumps(rows, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
