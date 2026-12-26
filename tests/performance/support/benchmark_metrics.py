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


def collect_package_versions(distribution_package_names: Iterable[str]) -> dict[str, str | None]:
    """Look up installed distribution versions by package name.

    Args:
        distribution_package_names: Distribution names reported in the benchmark environment.
    """
    package_versions_by_name: dict[str, str | None] = {}
    for distribution_package_name in distribution_package_names:
        try:
            package_versions_by_name[distribution_package_name] = version(
                distribution_package_name
            )
        except PackageNotFoundError:
            package_versions_by_name[distribution_package_name] = None
    return package_versions_by_name


def capture_environment_metadata(*distribution_package_names: str) -> dict[str, Any]:
    """Capture platform, memory, and dependency versions for a benchmark report.

    Args:
        distribution_package_names: Distribution names whose versions are recorded.
    """
    return {
        "os": platform.platform(),
        "cpu": platform.processor(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "ram_bytes": psutil.virtual_memory().total,
        "packages": collect_package_versions(distribution_package_names),
    }


def prepare_benchmark_output_path(report_output_path: Path) -> Path:
    """Resolve a fresh benchmark output path and create its parent directory.

    Args:
        report_output_path: Caller-selected benchmark output path.
    """
    resolved_output_path = report_output_path.expanduser().resolve()
    if resolved_output_path.exists():
        raise ValueError(
            f"Choose a fresh benchmark output path: {resolved_output_path}"
        )
    resolved_output_path.parent.mkdir(parents=True, exist_ok=True)
    return resolved_output_path


def write_benchmark_report(report_output_path: Path, benchmark_report_payload: dict[str, Any]) -> None:
    """Write one benchmark report as readable UTF-8 JSON.

    Args:
        report_output_path: Destination report file path.
        benchmark_report_payload: Structured benchmark report to serialize.
    """
    report_output_path.write_text(
        json.dumps(benchmark_report_payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf8",
    )


@contextmanager
def measure_memory_usage(sampling_interval_seconds: float = 0.01):
    """Sample resident memory usage for a benchmark code block.

    Args:
        sampling_interval_seconds: Delay in seconds between resident-memory samples.
    """
    benchmark_process_handle = psutil.Process()
    sampling_stop_event = threading.Event()
    initial_rss_bytes = benchmark_process_handle.memory_info().rss
    process_rss_byte_samples = [initial_rss_bytes]

    def capture_resident_memory_usage() -> None:
        """Append resident memory samples until sampling is stopped."""
        while not sampling_stop_event.wait(sampling_interval_seconds):
            process_rss_byte_samples.append(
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
        memory_sample_result["rss_peak"] = max(process_rss_byte_samples)


def calculate_percentile_value(
    measured_sample_values: Iterable[float], requested_percentile_fraction: float
) -> float:
    """Calculate one linearly interpolated percentile from sample values.

    Args:
        measured_sample_values: Sample values to order and summarize.
        requested_percentile_fraction: Fractional percentile position between zero and one.
    """
    ordered_sample_values = sorted(measured_sample_values)
    if not ordered_sample_values:
        raise ValueError("Cannot summarize an empty sample")
    fractional_sample_position = (len(ordered_sample_values) - 1) * requested_percentile_fraction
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


def calculate_metric_summary(
    benchmark_measurement_rows: list[dict[str, Any]], selected_metric_name: str
) -> dict[str, float]:
    """Summarize one numeric metric across benchmark measurement rows.

    Args:
        benchmark_measurement_rows: Benchmark measurement rows to inspect.
        selected_metric_name: Metric field selected from each row.
    """
    selected_metric_values = [
        float(measurement_row_result[selected_metric_name])
        for measurement_row_result in benchmark_measurement_rows
        if selected_metric_name in measurement_row_result
        and measurement_row_result[selected_metric_name] is not None
    ]
    if not selected_metric_values:
        return {}
    return {
        "count": len(selected_metric_values),
        "median": statistics.median(selected_metric_values),
        "p95": calculate_percentile_value(selected_metric_values, 0.95),
        "min": min(selected_metric_values),
        "max": max(selected_metric_values),
    }


@contextmanager
def measure_elapsed_time():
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
