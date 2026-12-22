"""Check Chambolle TV denoising, RGB separation, and execution guards."""

import numpy as np
import pytest
from skimage.restoration import denoise_tv_chambolle

from astrophoto_software.basic_nodes.nodes.detail import tv_denoise
from astrophoto_software.basic_nodes.nodes.detail.tv_denoise import WEIGHT, process


def test_tv_denoise_matches_independent_spatial_channels():
    base = np.array(
        [
            [-1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0],
            [5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0],
            [-1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0],
            [5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0],
            [-1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0],
            [5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0],
            [-1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0],
            [5.0, -1.0, 5.0, -1.0, 5.0, -1.0, 5.0, -1.0],
        ],
        dtype=np.float32,
    )
    pixels = np.stack([base - 3.0, base, base + 6.0])

    actual = process(pixels, 0.001)
    expected = np.stack([denoise_tv_chambolle(channel, weight=0.001) for channel in pixels])

    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-6)
    assert actual.dtype == np.float32
    assert not np.allclose(actual, pixels)
    assert actual.min() < -1.0
    assert actual.max() > 1.0
    assert not np.allclose(actual, process(pixels, 0.01))


def test_weight_default_and_minimum_execute(run_detail):
    pixels = np.array(
        [
            [0.0, 5.0, 0.0, 5.0, 0.0],
            [5.0, 0.0, 5.0, 0.0, 5.0],
            [0.0, 5.0, 0.0, 5.0, 0.0],
            [5.0, 0.0, 5.0, 0.0, 5.0],
            [0.0, 5.0, 0.0, 5.0, 0.0],
        ],
        dtype=np.float32,
    )
    assert WEIGHT.default == 0.001
    assert WEIGHT.min == 0.0001
    assert WEIGHT.step == 0.0001

    default_result = run_detail(tv_denoise, pixels)
    minimum_result = run_detail(tv_denoise, pixels, weight=WEIGHT.min)

    np.testing.assert_allclose(default_result, process(pixels, 0.001), rtol=0, atol=1e-6)
    np.testing.assert_allclose(minimum_result, process(pixels, 0.0001), rtol=0, atol=1e-6)
    assert not np.allclose(default_result, minimum_result)


def test_execute_rejects_nonfinite_pixels(run_detail):
    pixels = np.zeros((5, 5), dtype=np.float32)
    pixels[2, 2] = np.nan

    with pytest.raises(ValueError, match="finite"):
        run_detail(tv_denoise, pixels)


def test_execute_rejects_bayer_mosaic(run_detail):
    with pytest.raises(ValueError, match="Bayer"):
        run_detail(tv_denoise, np.zeros((5, 5), dtype=np.float32), header={"BAYERPAT": "RGGB"})
