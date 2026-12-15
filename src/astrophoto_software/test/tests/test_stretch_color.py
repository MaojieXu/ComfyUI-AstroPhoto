"""Independent transfer functions, clipping, negative black levels and RGB axes."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.core.errors import StorageError


@pytest.mark.parametrize("kind", ["Linear", "Gamma", "Asinh", "Log"])
@pytest.mark.parametrize("scale", [1., 2.2])
def test_curve(write, execute, kind, scale):
    x = np.array([-1, 0, 0.001, 0.1, 0.5, 1, 1.2])
    data = x.clip(0, 1)
    expected, params = {
        "Linear": (data, dict(black=-100., white=65535.)),
        "Gamma": (data ** (1 / scale), dict(gamma=scale)),
        "Asinh": (np.arcsinh(scale * data) / np.arcsinh(scale), dict(strength=scale)),
        "Log": (np.log1p(scale * data) / np.log1p(scale), dict(strength=scale)),
    }[kind]
    path = write("curve.fit", np.tile(x * 65635 - 100 if kind == "Linear" else x, (8, 1)))
    output, = execute("Test" + kind + "Stretch", image=path, **params)
    actual = fits.getdata(output, memmap=False)
    np.testing.assert_allclose(actual, np.tile(expected, (8, 1)), atol=1e-6)
    assert (np.diff(actual) >= 0).all()


def test_rgb(write, execute, sky):
    rgb = np.stack([sky, sky * 2, sky * 3])
    path = write("rgb.fit", rgb)

    def check(name, expected, **params):
        dest, = execute("Test" + name, image=path, **params)
        np.testing.assert_allclose(fits.getdata(dest, memmap=False), expected, atol=1e-6)

    for index, color in enumerate(("red", "green", "blue")):
        expected = rgb.copy()
        expected[index] *= 2
        check("ColorBalance", expected, **{color + "_gain": 2.})
    lum = np.average(rgb, axis=0, weights=[0.2126, 0.7152, 0.0722])
    for sat in (0., 1., 2.):
        check("Saturation", rgb * sat + lum * (1 - sat), saturation=sat)
        check("Contrast", rgb * sat + 0.25 * (1 - sat), contrast=sat, pivot=0.25)
    mono = write("mono.fit", sky)
    for name in ("TestSaturation", "TestColorBalance"):
        with pytest.raises(StorageError, match="RGB"):
            execute(name, image=mono)
    for white in (0., -1.):
        with pytest.raises(StorageError, match="white"):
            execute("TestLinearStretch", image=mono, white=white)
