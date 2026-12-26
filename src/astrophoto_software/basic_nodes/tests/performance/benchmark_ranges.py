"""Opt-in small CPU benchmark for the unclipped Gamma transfer."""

import tracemalloc

import numpy

from astrophoto_software.basic_nodes.nodes.stretch.gamma_stretch import (
    stretch_gamma_image,
)

from . import measure_median_ms

IMAGE_SIDE_PIXELS = 1024


def test_gamma_transfer_range_timings():
    """Measure a single normalized grayscale ramp and trace one separate allocation peak."""
    source_image_pixels = numpy.linspace(
        0, 1, IMAGE_SIDE_PIXELS * IMAGE_SIDE_PIXELS, dtype=numpy.float32
    ).reshape(IMAGE_SIDE_PIXELS, IMAGE_SIDE_PIXELS)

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
    median_gamma_ms = measure_median_ms(render_gamma_image, baseline_gamma_pixels, timed_iteration_count=7)
    tracemalloc.start()
    try:
        render_gamma_image()
        peak_traced_bytes = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    print(
        f"Gamma: median {median_gamma_ms:.2f} ms, "
        f"traced peak {peak_traced_bytes / 2**20:.2f} MiB"
    )
