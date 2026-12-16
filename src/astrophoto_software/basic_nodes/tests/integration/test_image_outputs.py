"""Verify FITS details shared by processing nodes and their adapters."""

import numpy as np
import pytest
from astropy.io import fits


def test_background_writes_distinct_model_and_corrected_rgb(write, execute, sky):
    image = np.stack([sky, sky + 0.2, sky * 2])
    corrected, model = execute("AstroPhotoBackgroundExtraction", image=write("rgb.fit", image),
                               degree=2, strength=0.5, preserve_background=False, sample_radius=1)
    np.testing.assert_allclose(fits.getdata(model), image, atol=1e-4)
    np.testing.assert_allclose(fits.getdata(corrected), 0.5 * image, atol=1e-4)


@pytest.mark.parametrize("name", ["GaussianDenoise", "MedianDenoise", "BilateralDenoise", "UnsharpMask"])
def test_filter_keeps_missing_pixels_and_independent_channels(name, execute, write, sky):
    rgb = np.stack([sky, np.full_like(sky, 0.5), sky / 2])
    rgb[0, 3, 4] = np.nan
    source = write("noisy.fit", rgb)
    control = "amount" if name == "UnsharpMask" else "strength"
    for strength in (0., 1.):
        dest, = execute("AstroPhoto" + name, image=source, **{control: strength})
        actual = fits.getdata(dest)
        np.testing.assert_array_equal(np.isnan(actual), np.isnan(rgb))
        np.testing.assert_allclose(actual[1], 0.5, atol=1e-6)
        if strength == 0:
            np.testing.assert_array_equal(actual, rgb)
