"""Check contrast around a user-selected pivot."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.contrast import process


@pytest.mark.parametrize("amount", [0., 1., 2.])
def test_channel_contrast(rgb, amount):
    expected = rgb * amount + 0.25 * (1 - amount)
    np.testing.assert_allclose(process(rgb, 1, amount, pivot=0.25), expected, atol=1e-6)
