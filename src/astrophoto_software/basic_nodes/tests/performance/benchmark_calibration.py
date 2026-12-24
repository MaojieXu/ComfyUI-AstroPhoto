"""Opt-in CPU benchmark for image calibration."""

from statistics import median
from time import perf_counter

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.calibration.image_calibration import calibrate

SIZE = 1024


@pytest.mark.parametrize("calibration_type", ["light", "flat"])
def test_image_calibration(calibration_type):
    """Measure calibration with prepared image fixtures."""
    image = np.linspace(1000.0, 50000.0, SIZE * SIZE, dtype=np.float32).reshape(SIZE, SIZE)
    bias = np.full_like(image, 100.0)
    dark = np.full_like(image, 50.0)
    flat = np.linspace(0.8, 1.2, SIZE * SIZE, dtype=np.float32).reshape(SIZE, SIZE)

    def run():
        """Calibrate one prepared input with this benchmark's settings."""
        if calibration_type == "light":
            return calibrate(
                image,
                calibration_type="light",
                master_bias=bias,
                master_dark=dark,
                master_flat=flat,
                dark_contains_bias=False,
            )
        return calibrate(
            image,
            calibration_type="flat",
            master_bias=bias,
        )

    baseline = run()
    assert baseline.shape == image.shape
    assert baseline.dtype == np.float32
    assert np.isfinite(baseline).all()

    durations = []
    for _ in range(5):
        start = perf_counter()
        output = run()
        durations.append((perf_counter() - start) * 1000.0)
        np.testing.assert_array_equal(output, baseline)
    print(f"calibration_type={calibration_type}: median {median(durations):.2f} ms for {SIZE}x{SIZE} float32")
