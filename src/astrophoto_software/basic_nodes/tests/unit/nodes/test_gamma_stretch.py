"""Check the gamma stretch transfer function and clipping."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.gamma_stretch import process


@pytest.mark.parametrize("gamma", [1., 2.2])
def test_transfer_curve(curve, gamma):
    data = curve.clip(0, 1)
    actual = process(curve.copy(), scale=1, gamma=gamma)
    np.testing.assert_allclose(actual, data ** (1 / gamma), atol=1e-6)
    assert (np.diff(actual) >= 0).all()
