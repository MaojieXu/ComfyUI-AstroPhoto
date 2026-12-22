"""Check unsharp masking, preview scaling, and execution guards."""

import numpy as np
import pytest
from scipy.ndimage import gaussian_filter

from astrophoto_software.basic_nodes.nodes.detail import unsharp_mask
from astrophoto_software.basic_nodes.nodes.detail.unsharp_mask import process


def test_unsharp_mask_matches_independent_spatial_formula_without_clipping():
    base = np.zeros((9, 9), dtype=np.float32)
    base[:, 4:] = 10.0
    pixels = np.stack([base - 3.0, base, base + 7.0])

    actual = process(pixels, 1.0, 0.5)
    blurred = gaussian_filter(pixels, sigma=1.0, axes=(-2, -1), mode="reflect")
    expected = pixels + 0.5 * (pixels - blurred)

    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-5)
    assert actual.dtype == np.float32
    assert actual[0].min() < -3.0
    assert actual[2].max() > 17.0


def test_execute_scales_unsharp_radius_with_preview(run_detail):
    pixels = np.random.default_rng(13).normal(size=(11, 11)).astype(np.float32)

    preview = run_detail(unsharp_mask, pixels, scale_x=0.5, scale_y=0.5)

    np.testing.assert_allclose(preview, process(pixels, 0.5, 0.5), rtol=0, atol=1e-5)
    assert not np.allclose(preview, process(pixels, 1.0, 0.5))


def test_execute_rejects_nonfinite_pixels(run_detail):
    pixels = np.zeros((5, 5), dtype=np.float32)
    pixels[2, 2] = np.nan

    with pytest.raises(ValueError, match="finite"):
        run_detail(unsharp_mask, pixels)


def test_execute_rejects_bayer_mosaic(run_detail):
    with pytest.raises(ValueError, match="Bayer"):
        run_detail(unsharp_mask, np.zeros((5, 5), dtype=np.float32), header={"BAYERPAT": "RGGB"})
