"""Shared harness for display-preview benchmarks: synthetic frames, isolated timing, RSS and image metrics."""

import json
import math
import os
import statistics
import subprocess
import sys
import time
from io import BytesIO
from pathlib import Path

import numpy as np
import psutil
from astropy.io import fits
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
DISPLAY_WIDTH = 320


def synthetic_frame(height, width, channels, dtype="float32", noise=0.5, seed=7):
    """Build a reproducible frame with sky noise, nebulosity, stars and a blank patch."""
    rng = np.random.default_rng(seed)
    background = 1200.0
    sky = rng.normal(background, background * noise / 100.0, (height, width))
    rows, columns = np.ogrid[:height, :width]
    for _ in range(4):
        row, column = rng.uniform(0.2, 0.8) * height, rng.uniform(0.2, 0.8) * width
        sigma = rng.uniform(0.06, 0.22) * height
        sky += rng.uniform(1200.0, 9000.0) * np.exp(-((rows - row) ** 2 + (columns - column) ** 2) / (2 * sigma ** 2))
    for _ in range(max(64, height * width // 20000)):
        row, column = rng.integers(4, height - 4), rng.integers(4, width - 4)
        sky[row - 1:row + 2, column - 1:column + 2] += rng.uniform(2000.0, 30000.0)
    sky = np.clip(sky, 0.0, 65535.0)
    planes = [sky * (1.0 + 0.08 * index) for index in range(channels)]
    frame = np.stack(planes) if channels > 1 else planes[0]
    if dtype == "uint16":
        frame = frame.astype(np.uint16)
        frame[8:40, 8:40] = 0
        return frame, 0
    frame = (frame / 65535.0).astype(np.float32)
    frame[8:40, 8:40] = np.nan
    return frame, None


def write_frame(path, frame, blank=None, compression=None):
    """Write a benchmark frame with the headers the display path expects."""
    header = fits.Header({"ROWORDER": "BOTTOM-UP", "OBJECT": "benchmark"})
    if blank is not None:
        header["BLANK"] = blank
    if compression:
        level = -1 if frame.dtype.kind == "f" else 16
        table = fits.CompImageHDU(frame, header=header, compression_type=compression, quantize_level=level)
        fits.HDUList([fits.PrimaryHDU(), table]).writeto(path, overwrite=True)
        return
    fits.writeto(path, frame, header, overwrite=True)


def write_reduced_linear(source, destination, factor):
    """Prepare the same reduced linear FITS the file preview cache stores."""
    from astrophoto.assets.fits import inspect_fits, preview_dimensions
    from astrophoto.workflow.preview.frames import write_linear_fits

    info, _ = inspect_fits(source)
    size = preview_dimensions(info.width, info.height, 0, resize_factor=factor)
    Path(destination).unlink(missing_ok=True)
    write_linear_fits(source, destination, size, info, lambda: None)


def peak_bytes():
    """Peak resident memory of this process, in bytes."""
    if sys.platform.startswith("linux") or sys.platform == "darwin":
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak * 1024 if sys.platform.startswith("linux") else peak
    return psutil.Process().memory_info().peak_wset


def measure(call, repeats, reset=None):
    """Warm the request once, then report wall/CPU time and the peak RSS of the timed runs."""
    call()
    if reset is not None:
        reset()
    peak_before = peak_bytes()
    started = psutil.Process().cpu_times()
    wall = []
    for _ in range(repeats):
        begin = time.perf_counter()
        result = call()
        wall.append((time.perf_counter() - begin) * 1000)
    finished = psutil.Process().cpu_times()
    peak_after = peak_bytes()
    cpu = (finished.user - started.user + finished.system - started.system) * 1000 / repeats
    return result, {"wall_ms": statistics.median(wall), "wall_runs": wall, "cpu_ms": cpu,
                    "peak_mib": max(0, peak_after - peak_before) / 2**20, "peak_abs_mib": peak_after / 2**20}


def isolated(script, arguments, env=None):
    """Run one measurement in a fresh interpreter so its peak RSS is attributable."""
    completed = subprocess.run([sys.executable, str(script), *arguments], capture_output=True, text=True,
                               env={**os.environ, "PYTHONPATH": str(ROOT), **(env or {})}, timeout=1800)
    if completed.returncode != 0:
        raise RuntimeError(f"{' '.join(arguments)} failed:\n{completed.stderr[-4000:]}")
    return json.loads(completed.stdout.strip().splitlines()[-1])


def decode_png(png):
    with Image.open(BytesIO(png)) as image:
        return np.asarray(image)


def _downscale(pixels, width):
    if pixels.shape[1] <= width:
        return pixels
    height = max(1, round(pixels.shape[0] * width / pixels.shape[1]))
    return np.asarray(Image.fromarray(pixels).resize((width, height), Image.Resampling.BILINEAR))


def _diff(candidate, reference):
    delta = np.abs(candidate.astype(np.int16) - reference.astype(np.int16))
    return {
        "mean": float(delta.mean()),
        "p95": float(np.percentile(delta, 95)),
        "p99": float(np.percentile(delta, 99)),
        "max": int(delta.max()),
        "over2": float((delta > 2).mean() * 100),
    }


def image_metrics(png, reference_png, display_width=DISPLAY_WIDTH):
    """Compare a preview with the reference at native size and at node-widget size."""
    pixels, reference = decode_png(png), decode_png(reference_png)
    if pixels.shape != reference.shape:
        raise ValueError(f"Preview shape {pixels.shape} differs from reference {reference.shape}")
    return {
        "native": _diff(pixels, reference),
        "display": _diff(_downscale(pixels, display_width), _downscale(reference, display_width)),
        "median": float(np.median(pixels)),
        "median_delta": float(np.median(pixels.astype(np.int16) - reference.astype(np.int16))),
        "noise": float(np.std(pixels.astype(np.float64))),
        "reference_noise": float(np.std(reference.astype(np.float64))),
        "clipped_percent": float(((pixels == 0) | (pixels == 255)).mean() * 100),
        "reference_clipped_percent": float(((reference == 0) | (reference == 255)).mean() * 100),
    }


def curve_metrics(curve, reference_curve):
    """Report how far the stretch parameters moved from the reference."""
    result = []
    for index, (item, reference) in enumerate(zip(curve, reference_curve)):
        result.append({
            "channel": index,
            "black_delta": item[0] - reference[0],
            "white_delta": item[1] - reference[1],
            "midtone_delta_percent": (item[2] - reference[2]) / reference[2] * 100 if reference[2] else math.nan,
        })
    return result


def psnr(png, reference_png):
    """Peak signal-to-noise ratio against the reference, in dB."""
    pixels, reference = decode_png(png).astype(np.float64), decode_png(reference_png).astype(np.float64)
    error = ((pixels - reference) ** 2).mean()
    return math.inf if error == 0 else 10 * math.log10(255.0 ** 2 / error)
