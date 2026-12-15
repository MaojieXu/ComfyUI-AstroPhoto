"""Isolated impulses, sky noise, channel separation and preview scaling."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.test.nodes import gaussian_denoise, median_denoise, bilateral_denoise, unsharp_mask


@pytest.mark.parametrize("name", ["TestGaussianDenoise", "TestMedianDenoise", "TestBilateralDenoise", "TestUnsharpMask"])
def test_noise_edges_and_missing_pixels(name, execute, write):
    rng = np.random.default_rng(38)
    plane = rng.normal(0.15, 0.01, (64, 64)).astype("f4")
    plane[:, 32:] += 0.6
    plane[40, 15] = 1.
    rgb = np.stack([plane, np.full_like(plane, 0.5), plane / 2])
    rgb[0, 62, 62] = np.nan
    path = write("noisy.fit", rgb)
    param = "amount" if name == "TestUnsharpMask" else "strength"

    def run(value, **kw):
        dest, = execute(name, image=path, **{param: value}, **kw)
        return fits.getdata(dest, memmap=False)

    np.testing.assert_array_equal(run(0.), rgb)
    actual = run(1.)
    np.testing.assert_array_equal(np.isnan(actual), np.isnan(rgb))
    np.testing.assert_allclose(actual[1], 0.5, atol=1e-6)
    out = actual[0]
    assert out[20, 40] - out[20, 20] > 0.4
    if name == "TestUnsharpMask":
        assert out[40, 15] > 1
        np.testing.assert_array_equal(run(1., threshold=1.), rgb)
    else:
        assert out[5:25, 5:25].var() < plane[5:25, 5:25].var()
        if name == "TestMedianDenoise":
            assert out[40, 15] < 0.2
        if name == "TestBilateralDenoise":
            assert out[20, 32] - out[20, 31] > 0.5


@pytest.mark.parametrize("operation,controls", [
    (gaussian_denoise.process, lambda r: dict(sigma=r, strength=0.5)),
    (median_denoise.process, lambda r: dict(radius=r, strength=1.)),
    (bilateral_denoise.process, lambda r: dict(sigma_spatial=r, sigma_color=0.02, strength=0.7)),
    (unsharp_mask.process, lambda r: dict(radius=r, amount=1., threshold=0.)),
])
def test_spatial_scale_only(operation, controls, sky):
    sky[30:33, 30:33] += 0.02
    down = operation(sky, 0.5, **controls(2))
    np.testing.assert_allclose(down, operation(sky, 1., **controls(1)), atol=1e-6)
    assert not np.allclose(down, operation(sky, 1., **controls(2)))
