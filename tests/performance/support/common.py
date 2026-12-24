"""Environment, timing and reporting helpers shared by public benchmarks."""

from __future__ import annotations

import json
import platform
import statistics
import threading
import time
from collections.abc import Iterable
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import psutil


def package_versions(names: Iterable[str]) -> dict[str, str | None]:
    values: dict[str, str | None] = {}
    for name in names:
        try:
            values[name] = version(name)
        except PackageNotFoundError:
            values[name] = None
    return values


def environment(*packages: str) -> dict[str, Any]:
    return {
        "os": platform.platform(),
        "cpu": platform.processor(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "ram_bytes": psutil.virtual_memory().total,
        "packages": package_versions(packages),
    }


def prepare_output(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved.exists():
        raise ValueError(f"Choose a fresh benchmark output path: {resolved}")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    return resolved


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf8")


@contextmanager
def memory_sampler(interval_s: float = 0.01):
    process = psutil.Process()
    stop = threading.Event()
    start = process.memory_info().rss
    samples = [start]

    def sample() -> None:
        while not stop.wait(interval_s):
            samples.append(process.memory_info().rss)

    thread = threading.Thread(target=sample, name="astrophoto-bench-memory", daemon=True)
    thread.start()
    result = {"rss_start": start, "rss_peak": start}
    try:
        yield result
    finally:
        stop.set()
        thread.join()
        result["rss_peak"] = max(samples)


def percentile(values: Iterable[float], value: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("Cannot summarize an empty sample")
    position = (len(ordered) - 1) * value
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def summarize(rows: list[dict[str, Any]], metric: str) -> dict[str, float]:
    values = [float(row[metric]) for row in rows if metric in row and row[metric] is not None]
    if not values:
        return {}
    return {
        "count": len(values),
        "median": statistics.median(values),
        "p95": percentile(values, 0.95),
        "min": min(values),
        "max": max(values),
    }


@contextmanager
def timed():
    wall_start = time.perf_counter()
    cpu_start = time.process_time()
    result: dict[str, float] = {}
    try:
        yield result
    finally:
        result["wall_s"] = time.perf_counter() - wall_start
        result["cpu_s"] = time.process_time() - cpu_start
