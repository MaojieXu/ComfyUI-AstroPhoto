"""Opt-in small CPU benchmark for the unclipped Gamma transfer."""

import tracemalloc
from statistics import median
from time import perf_counter

import numpy

from astrophoto_software.basic_nodes.nodes.stretch.gamma_stretch import (
    stretch_gamma_image,
)


def test_gamma_transfer_range_timings():
    """Measure gamma correction across the declared sample ranges."""
    source_image_pixels = numpy.linspace(
        0, 1, 1024 * 1024, dtype=numpy.float32
    ).reshape(1024, 1024)

    def render_gamma_image():
        """Render the selected range using the current gamma setting.

        Returns:
            Float32 gamma-stretched image pixels.
        """
        return stretch_gamma_image(source_image_pixels, 2.2)

    baseline_gamma_pixels = render_gamma_image()
    assert baseline_gamma_pixels.dtype == numpy.float32
    assert baseline_gamma_pixels.min() == 0
    assert baseline_gamma_pixels.max() == 1
    duration_millisecond_samples = []
    for _timing_iteration_index in range(7):
        iteration_start_time = perf_counter()
        iteration_gamma_pixels = render_gamma_image()
        duration_millisecond_samples.append(
            (perf_counter() - iteration_start_time) * 1000
        )
        numpy.testing.assert_array_equal(
            iteration_gamma_pixels, baseline_gamma_pixels
        )
    tracemalloc.start()
    try:
        render_gamma_image()
        peak_traced_bytes = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    print(
        f"Gamma: median {median(duration_millisecond_samples):.2f} ms, "
        f"traced peak {peak_traced_bytes / 2**20:.2f} MiB"
    )
