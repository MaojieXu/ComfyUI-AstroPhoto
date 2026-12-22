"""Check Gaussian spatial filtering, preview scaling, and execution guards."""

import numpy as np
import pytest
from scipy.ndimage import gaussian_filter

from astrophoto_software.basic_nodes.nodes.detail import gaussian_denoise
from astrophoto_software.basic_nodes.nodes.detail.gaussian_denoise import process


def test_gaussian_matches_independent_spatial_kernel():
    pixels = np.zeros((9, 9), dtype=np.float32)
    pixels[4, 4] = 4.0
    offsets = np.arange(-3, 4)
    weights = np.exp(-0.5 * (offsets / 0.8) ** 2)
    weights /= weights.sum()
    expected = np.zeros_like(pixels)
    expected[1:8, 1:8] = 4.0 * np.outer(weights, weights)

    actual = process(pixels, 0.8)

    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-6)
    assert actual.dtype == np.float32


def test_gaussian_filters_rgb_planes_independently_without_clipping():
    pixels = np.empty((3, 9, 9), dtype=np.float32)
    pixels[0] = -3.0
    pixels[1] = 0.0
    pixels[2] = 7.0
    pixels[:, 4, 4] += 4.0

    actual = process(pixels, 0.8)
    expected = np.stack([gaussian_filter(channel, sigma=0.8, mode="reflect") for channel in pixels])

    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-6)
    assert actual[0, 0, 0] == -3.0
    assert actual[2, 4, 4] > 7.0


def test_execute_scales_gaussian_radius_with_preview(run_detail):
    pixels = np.random.default_rng(7).normal(size=(11, 11)).astype(np.float32)

    preview = run_detail(gaussian_denoise, pixels, scale_x=0.5, scale_y=0.5)

    np.testing.assert_allclose(preview, process(pixels, 0.8, 0.5), rtol=0, atol=1e-6)
    assert not np.allclose(preview, process(pixels, 0.8))


def test_execute_rejects_nonfinite_pixels(run_detail):
    pixels = np.zeros((5, 5), dtype=np.float32)
    pixels[2, 2] = np.nan

    with pytest.raises(ValueError, match="finite"):
        run_detail(gaussian_denoise, pixels)


def test_execute_rejects_bayer_mosaic(run_detail):
    with pytest.raises(ValueError, match="Bayer"):
        run_detail(gaussian_denoise, np.zeros((5, 5), dtype=np.float32), header={"BAYERPAT": "RGGB"})
