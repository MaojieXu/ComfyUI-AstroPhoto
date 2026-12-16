"""Check the model independently of the corrected display."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto_software.test.nodes.background_extraction import extract


def _sky_sample(sky, degree):
    smooth = sky + 0.002 * np.linspace(-1, 1, 64) ** degree
    model = np.stack([smooth, smooth + 0.2, smooth * 2])
    image = model.copy()
    image[:, 30, 30] += 0.5
    return image, model


def _assert_correction(result, background, image, model, strength, preserve):
    np.testing.assert_allclose(background, model, atol=1e-4)
    offset = np.median(model, axis=(1, 2), keepdims=True) if preserve else 0
    np.testing.assert_allclose(result, image - strength * (model - offset), atol=1e-4)


@pytest.mark.parametrize("degree", [1, 2, 3])
@pytest.mark.parametrize("strength", [0., 0.5, 1.])
@pytest.mark.parametrize("preserve", [False, True])
def test_sky_model(sky, degree, strength, preserve):
    image, model = _sky_sample(sky, degree)
    result, background = extract(image, scale=1, sample_points=None, grid_size=12, sample_radius=1,
                                 degree=degree, rejection_sigma=2.5, strength=strength, preserve_background=preserve)
    _assert_correction(result, background, image, model, strength, preserve)


@pytest.mark.parametrize("degree, strength, preserve", [(1, 0., False), (2, 0.5, True), (3, 1., False)])
def test_sky_model_fits(write, execute, sky, degree, strength, preserve):
    image, model = _sky_sample(sky, degree)
    result, background = execute("TestBackgroundExtraction", image=write("rgb.fit", image),
                                 degree=degree, strength=strength, preserve_background=preserve, sample_radius=1)
    _assert_correction(fits.getdata(result, memmap=False), fits.getdata(background, memmap=False),
                       image, model, strength, preserve)


@pytest.mark.parametrize("degree,minimum", [(1, 3), (2, 6), (3, 10)])
def test_manual_points_override_grid(sky, degree, minimum):
    def fit(points):
        return extract(sky, 1, points, 10, 1, degree, 3, 1)[1]

    with pytest.raises(ValueError, match="outside"):
        fit([(64, 0)])
    with pytest.raises(ValueError, match=f"{minimum} independent"):
        fit([(i, 10) for i in range(5, 20)] * 2)
    points = [(x, y) for x in range(4, 60, 10) for y in range(4, 60, 10)]
    np.testing.assert_allclose(fit(points), sky, atol=1e-4)
    np.testing.assert_allclose(fit([]), sky, atol=1e-4)
