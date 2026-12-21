"""Synthetic images for basic nodes."""

import numpy as np
import pytest
from astropy.io import fits
from scipy.ndimage import gaussian_filter


@pytest.fixture
def write(tmp_path):
    def save(name, data, order="TOP-DOWN", exposure=30):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        header = fits.Header({"ROWORDER": order, "EXPTIME": exposure, "BUNIT": "adu"})
        fits.writeto(path, np.asarray(data, dtype=np.float32), header)
        return str(path)

    return save


@pytest.fixture
def stars():
    rng = np.random.default_rng(784)
    points = np.zeros((256, 256))
    y, x = rng.integers(18, 238, size=(2, 34))
    points[y, x] = rng.uniform(4, 12, size=len(y))
    return (gaussian_filter(points, 1.8) + rng.normal(0.02, 0.0005, points.shape)).astype("f4")


@pytest.fixture
def sky():
    y, x = np.mgrid[-1:1:64j, -1:1:64j]
    return (0.2 + 0.02 * x - 0.03 * y).astype("f4")
