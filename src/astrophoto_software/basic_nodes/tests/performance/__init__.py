"""Timing helpers for opt-in workloads and isolated checks with a simulated clock."""

from collections.abc import Callable
from statistics import median
from time import perf_counter

import numpy


def measure_median_ms[TImagePixels](
    prepared_image_operation: Callable[[], TImagePixels], baseline_image_pixels: TImagePixels, *, timed_iteration_count: int
) -> float:
    """Time the image operation alone and compare every result to the warm-up output.

    Args:
        prepared_image_operation: Computation on one image or a list of regions.
        baseline_image_pixels: Expected pixels produced by the untimed warm-up.
        timed_iteration_count: Number of timed samples specified by the benchmark.

    Returns:
        Median elapsed time in milliseconds, excluding the pixel comparisons.
    """
    elapsed_samples_ms = []
    for _ in range(timed_iteration_count):
        iteration_start_seconds = perf_counter()
        iteration_image_pixels = prepared_image_operation()
        elapsed_samples_ms.append((perf_counter() - iteration_start_seconds) * 1000.0)
        numpy.testing.assert_array_equal(iteration_image_pixels, baseline_image_pixels)
    return median(elapsed_samples_ms)
