"""Opt-in small CPU benchmark for shared region background statistics."""

import numpy

from astrophoto_software.basic_nodes.nodes.background.background_neutralization import (
    normalize_rgb_background_levels,
)

from . import measure_median_ms

SAMPLING_REGION_COUNT = 144
IMAGE_SIDE_PIXELS = 32


def test_rgb_region_measurement_timings():
    """Benchmark region measurement on the chosen image fixture."""
    background_channel_levels = numpy.array([100, 200, 300], dtype="f4")
    synthetic_rgb_pixels = numpy.broadcast_to(
        background_channel_levels[:, None, None],
        (3, IMAGE_SIDE_PIXELS, IMAGE_SIDE_PIXELS),
    ).copy()
    synthetic_rgb_pixels[:, 7, 11] += 500.0

    def normalize_sky_regions():
        """Neutralize each prepared region before comparing the resulting pixels.

        Returns:
            Repeated neutralized RGB image arrays for regions of identical content.
        """
        return [
            normalize_rgb_background_levels(
                synthetic_rgb_pixels,
                (0, 0, IMAGE_SIDE_PIXELS, IMAGE_SIDE_PIXELS),
            )
            for _ in range(SAMPLING_REGION_COUNT)
        ]

    baseline_region_pixels = normalize_sky_regions()
    numpy.testing.assert_array_equal(
        baseline_region_pixels[0][:, 0, 0], [200, 200, 200]
    )

    median_normalization_ms = measure_median_ms(normalize_sky_regions, baseline_region_pixels, timed_iteration_count=5)
    print(
        f"median {median_normalization_ms:.2f} ms for "
        f"{SAMPLING_REGION_COUNT}x{IMAGE_SIDE_PIXELS}x{IMAGE_SIDE_PIXELS} RGB regions"
    )
