"""Check the asinh stretch transfer function and clipping."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.asinh_stretch import process


@pytest.mark.parametrize("strength", [1., 2.2])
def test_transfer_curve(curve, strength):
    data = curve.clip(0, 1)
    actual = process(curve.copy(), scale=1, strength=strength)
    np.testing.assert_allclose(actual, np.arcsinh(strength * data) / np.arcsinh(strength), atol=1e-6)
    assert (np.diff(actual) >= 0).all()
