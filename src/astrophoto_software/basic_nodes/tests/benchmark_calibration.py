"""Opt-in CPU benchmark for image calibration."""

from statistics import median
from time import perf_counter

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.calibration.image_calibration import calibrate

SIZE = 1024


@pytest.mark.parametrize("calibration_type", ["light", "flat"])
@pytest.mark.parametrize("normalization", ["median", "mean"])
def test_image_calibration(calibration_type, normalization):
    image = np.linspace(1000.0, 50000.0, SIZE * SIZE, dtype=np.float32).reshape(SIZE, SIZE)
    bias = np.full_like(image, 100.0)
    dark = np.full_like(image, 50.0)
    flat = np.linspace(0.8, 1.2, SIZE * SIZE, dtype=np.float32).reshape(SIZE, SIZE)

    def run():
        if calibration_type == "light":
            return calibrate(
                image,
                calibration_type="light",
                master_bias=bias,
                master_dark=dark,
                master_flat=flat,
                dark_contains_bias=False,
                flat_normalization=normalization,
            )
        return calibrate(
            image,
            calibration_type="flat",
            master_bias=bias,
            normalize_flat_output=True,
            flat_normalization=normalization,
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
    print(
        f"calibration_type={calibration_type} normalization={normalization}: "
        f"median {median(durations):.2f} ms for {SIZE}x{SIZE} float32"
    )
