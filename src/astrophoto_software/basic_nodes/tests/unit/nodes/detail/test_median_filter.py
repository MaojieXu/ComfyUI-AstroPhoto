"""Check spatial median filtering, preview scaling, and execution guards."""

import numpy as np
import pytest
from scipy.ndimage import median_filter as reference_median_filter

from astrophoto_software.basic_nodes.nodes.detail import median_filter
from astrophoto_software.basic_nodes.nodes.detail.median_filter import process


def test_median_filter_matches_independent_spatial_windows():
    base = np.array(
        [
            [-2.0, 1.0, 7.0, 0.0, 3.0, -1.0, 4.0],
            [5.0, 0.0, 9.0, 2.0, -2.0, 6.0, 1.0],
            [1.0, 8.0, 0.0, 4.0, 7.0, 2.0, -3.0],
            [6.0, -1.0, 3.0, 12.0, 1.0, 5.0, 0.0],
            [0.0, 4.0, 2.0, 1.0, 9.0, -2.0, 3.0],
            [7.0, 2.0, -4.0, 5.0, 0.0, 3.0, 6.0],
            [-1.0, 3.0, 1.0, 6.0, 4.0, 8.0, 2.0],
        ],
        dtype=np.float32,
    )
    pixels = np.stack([base - 2.0, base, base + 4.0])

    actual = process(pixels, 5)
    expected = np.stack([reference_median_filter(channel, size=5, mode="reflect") for channel in pixels])

    np.testing.assert_array_equal(actual, expected)
    assert actual.dtype == np.float32
    assert actual.min() < 0.0
    assert actual.max() > 1.0


def test_execute_scales_median_radius_with_preview(run_detail):
    pixels = np.random.default_rng(11).integers(-3, 10, size=(9, 9)).astype(np.float32)

    preview = run_detail(median_filter, pixels, scale_x=0.5, scale_y=0.5, size="7")

    np.testing.assert_array_equal(preview, process(pixels, 5))
    assert not np.array_equal(preview, process(pixels, 7))


def test_execute_rejects_nonfinite_pixels(run_detail):
    pixels = np.zeros((5, 5), dtype=np.float32)
    pixels[2, 2] = np.nan

    with pytest.raises(ValueError, match="finite"):
        run_detail(median_filter, pixels)


def test_execute_rejects_bayer_mosaic(run_detail):
    with pytest.raises(ValueError, match="Bayer"):
        run_detail(median_filter, np.zeros((5, 5), dtype=np.float32), header={"BAYERPAT": "RGGB"})
