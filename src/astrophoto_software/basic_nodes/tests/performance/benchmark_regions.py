"""Opt-in small CPU benchmark for shared region background statistics."""

from statistics import median
from time import perf_counter

import numpy

from astrophoto_software.basic_nodes.nodes.background.background_neutralization import (
    normalize_rgb_background_levels,
)

SAMPLING_REGION_COUNT = 144
IMAGE_SIDE_PIXELS = 32


def test_rgb_region_measurement_timings():
    """Benchmark region measurement on the chosen image fixture."""
    background_channel_levels = numpy.array([100, 200, 300], dtype="f4")
    synthetic_rgb_image = numpy.broadcast_to(
        background_channel_levels[:, None, None],
        (3, IMAGE_SIDE_PIXELS, IMAGE_SIDE_PIXELS),
    ).copy()
    synthetic_rgb_image[:, 7, 11] += 500.0

    def measure_sampling_regions():
        """Measure the prepared sampling regions.

        Returns:
            Repeated neutralized RGB image arrays for regions of identical content.
        """
        return [
            normalize_rgb_background_levels(
                synthetic_rgb_image,
                (0, 0, IMAGE_SIDE_PIXELS, IMAGE_SIDE_PIXELS),
            )
            for region_sample_index in range(SAMPLING_REGION_COUNT)
        ]

    baseline_region_pixels = measure_sampling_regions()
    numpy.testing.assert_array_equal(
        baseline_region_pixels[0][:, 0, 0], [200, 200, 200]
    )

    duration_millisecond_samples = []
    for _timing_iteration_index in range(5):
        iteration_start_time = perf_counter()
        iteration_region_pixels = measure_sampling_regions()
        duration_millisecond_samples.append(
            (perf_counter() - iteration_start_time) * 1000.0
        )
        numpy.testing.assert_array_equal(
            iteration_region_pixels, baseline_region_pixels
        )
    print(
        f"median {median(duration_millisecond_samples):.2f} ms for "
        f"{SAMPLING_REGION_COUNT}x{IMAGE_SIDE_PIXELS}x{IMAGE_SIDE_PIXELS} RGB regions"
    )
