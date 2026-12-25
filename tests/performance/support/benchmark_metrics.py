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
    """Look up installed distribution versions by package name.

    Args:
        names: Distribution names reported in the benchmark environment.
    """
    package_versions_by_name: dict[str, str | None] = {}
    for distribution_package_name in names:
        try:
            package_versions_by_name[distribution_package_name] = version(
                distribution_package_name
            )
        except PackageNotFoundError:
            package_versions_by_name[distribution_package_name] = None
    return package_versions_by_name


def environment(*packages: str) -> dict[str, Any]:
    """Capture platform, memory, and dependency versions for a benchmark report.

    Args:
        packages: Distribution names whose versions are recorded.
    """
    return {
        "os": platform.platform(),
        "cpu": platform.processor(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "ram_bytes": psutil.virtual_memory().total,
        "packages": package_versions(packages),
    }


def prepare_output(path: Path) -> Path:
    """Resolve a fresh benchmark output path and create its parent directory.

    Args:
        path: Caller-selected benchmark output path.
    """
    resolved_output_path = path.expanduser().resolve()
    if resolved_output_path.exists():
        raise ValueError(
            f"Choose a fresh benchmark output path: {resolved_output_path}"
        )
    resolved_output_path.parent.mkdir(parents=True, exist_ok=True)
    return resolved_output_path


def write_report(path: Path, report: dict[str, Any]) -> None:
    """Write one benchmark report as readable UTF-8 JSON.

    Args:
        path: Destination report file path.
        report: Structured benchmark report to serialize.
    """
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf8")


@contextmanager
def memory_sampler(interval_s: float = 0.01):
    """Sample resident memory usage for a benchmark code block.

    Args:
        interval_s: Delay in seconds between resident-memory samples.
    """
    benchmark_process_handle = psutil.Process()
    sampling_stop_event = threading.Event()
    initial_rss_bytes = benchmark_process_handle.memory_info().rss
    resident_memory_samples = [initial_rss_bytes]

    def capture_resident_memory_usage() -> None:
        """Append resident memory samples until sampling is stopped."""
        while not sampling_stop_event.wait(interval_s):
            resident_memory_samples.append(
                benchmark_process_handle.memory_info().rss
            )

    memory_sampler_thread = threading.Thread(
        target=capture_resident_memory_usage,
        name="astrophoto-bench-memory",
        daemon=True,
    )
    memory_sampler_thread.start()
    memory_sample_result = {
        "rss_start": initial_rss_bytes,
        "rss_peak": initial_rss_bytes,
    }
    try:
        yield memory_sample_result
    finally:
        sampling_stop_event.set()
        memory_sampler_thread.join()
        memory_sample_result["rss_peak"] = max(resident_memory_samples)


def percentile(values: Iterable[float], value: float) -> float:
    """Calculate one linearly interpolated percentile from sample values.

    Args:
        values: Sample values to order and summarize.
        value: Fractional percentile position between zero and one.
    """
    ordered_sample_values = sorted(values)
    if not ordered_sample_values:
        raise ValueError("Cannot summarize an empty sample")
    fractional_sample_position = (len(ordered_sample_values) - 1) * value
    lower_sample_index = int(fractional_sample_position)
    upper_sample_index = min(
        lower_sample_index + 1,
        len(ordered_sample_values) - 1,
    )
    linear_interpolation_fraction = (
        fractional_sample_position - lower_sample_index
    )
    return (
        ordered_sample_values[lower_sample_index]
        + (
            ordered_sample_values[upper_sample_index]
            - ordered_sample_values[lower_sample_index]
        )
        * linear_interpolation_fraction
    )


def summarize(rows: list[dict[str, Any]], metric: str) -> dict[str, float]:
    """Summarize one numeric metric across benchmark measurement rows.

    Args:
        rows: Benchmark measurement rows to inspect.
        metric: Metric field selected from each row.
    """
    selected_metric_values = [
        float(measurement_row_result[metric])
        for measurement_row_result in rows
        if metric in measurement_row_result
        and measurement_row_result[metric] is not None
    ]
    if not selected_metric_values:
        return {}
    return {
        "count": len(selected_metric_values),
        "median": statistics.median(selected_metric_values),
        "p95": percentile(selected_metric_values, 0.95),
        "min": min(selected_metric_values),
        "max": max(selected_metric_values),
    }


@contextmanager
def timed():
    """Measure wall-clock and process CPU elapsed seconds for a code block."""
    wall_clock_start_seconds = time.perf_counter()
    cpu_clock_start_seconds = time.process_time()
    elapsed_measurement_result: dict[str, float] = {}
    try:
        yield elapsed_measurement_result
    finally:
        elapsed_measurement_result["wall_s"] = (
            time.perf_counter() - wall_clock_start_seconds
        )
        elapsed_measurement_result["cpu_s"] = (
            time.process_time() - cpu_clock_start_seconds
        )
