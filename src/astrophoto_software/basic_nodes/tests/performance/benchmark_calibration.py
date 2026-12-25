"""Opt-in CPU benchmark for image calibration."""

from statistics import median
from time import perf_counter

import numpy
import pytest

from astrophoto_software.basic_nodes.nodes.calibration.image_calibration import (
    apply_image_calibration,
)

IMAGE_SIDE_PIXELS = 1024


@pytest.mark.parametrize("calibration_processing_mode", ["light", "flat"])
def test_calibration_processing_timings(calibration_processing_mode):
    """Measure calibration with prepared image fixtures."""
    source_image_pixels = numpy.linspace(
        1000.0,
        50000.0,
        IMAGE_SIDE_PIXELS * IMAGE_SIDE_PIXELS,
        dtype=numpy.float32,
    ).reshape(IMAGE_SIDE_PIXELS, IMAGE_SIDE_PIXELS)
    master_bias_pixels = numpy.full_like(source_image_pixels, 100.0)
    master_dark_pixels = numpy.full_like(source_image_pixels, 50.0)
    master_flat_pixels = numpy.linspace(
        0.8,
        1.2,
        IMAGE_SIDE_PIXELS * IMAGE_SIDE_PIXELS,
        dtype=numpy.float32,
    ).reshape(IMAGE_SIDE_PIXELS, IMAGE_SIDE_PIXELS)

    def run_calibration_benchmark_case():
        """Calibrate one prepared input with this benchmark's settings.

        Returns:
            Float32 calibrated image pixels for the selected processing mode.
        """
        if calibration_processing_mode == "light":
            return apply_image_calibration(
                source_image_pixels,
                calibration_processing_mode="light",
                master_bias_pixels=master_bias_pixels,
                master_dark_pixels=master_dark_pixels,
                master_flat_pixels=master_flat_pixels,
                has_master_dark_bias=False,
            )
        return apply_image_calibration(
            source_image_pixels,
            calibration_processing_mode="flat",
            master_bias_pixels=master_bias_pixels,
        )

    baseline_calibrated_pixels = run_calibration_benchmark_case()
    assert baseline_calibrated_pixels.shape == source_image_pixels.shape
    assert baseline_calibrated_pixels.dtype == numpy.float32
    assert numpy.isfinite(baseline_calibrated_pixels).all()

    duration_millisecond_samples = []
    for _timing_iteration_index in range(5):
        iteration_start_time = perf_counter()
        iteration_calibrated_pixels = run_calibration_benchmark_case()
        duration_millisecond_samples.append(
            (perf_counter() - iteration_start_time) * 1000.0
        )
        numpy.testing.assert_array_equal(
            iteration_calibrated_pixels, baseline_calibrated_pixels
        )
    print(
        f"calibration_type={calibration_processing_mode}: "
        f"median {median(duration_millisecond_samples):.2f} ms for "
        f"{IMAGE_SIDE_PIXELS}x{IMAGE_SIDE_PIXELS} float32"
    )
