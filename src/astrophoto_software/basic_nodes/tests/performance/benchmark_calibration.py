"""Opt-in CPU benchmark for image calibration."""

import numpy
import pytest

from astrophoto_software.basic_nodes.nodes.calibration.image_calibration import (
    apply_image_calibration,
)

from . import measure_median_ms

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
                is_bias_in_master_dark=False,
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

    median_calibration_ms = measure_median_ms(run_calibration_benchmark_case, baseline_calibrated_pixels, timed_iteration_count=5)
    print(
        f"calibration_type={calibration_processing_mode}: "
        f"median {median_calibration_ms:.2f} ms for "
        f"{IMAGE_SIDE_PIXELS}x{IMAGE_SIDE_PIXELS} float32"
    )
