"""Check saturation relative to the weighted luminance."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.saturation import process


@pytest.mark.parametrize("amount", [0., 1., 2.])
def test_saturation(rgb, amount):
    lum = np.average(rgb, axis=0, weights=[0.2126, 0.7152, 0.0722])
    np.testing.assert_allclose(process(rgb, 1, amount), rgb * amount + lum * (1 - amount), atol=1e-6)


def test_reject_monochrome(sky):
    with pytest.raises(ValueError, match="RGB"):
        process(sky, 1, 1.)
