"""Check contrast around a user-selected pivot."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.color.contrast import process


@pytest.mark.parametrize("amount", [0.0, 1.0, 2.0])
def test_channel_contrast(rgb, amount):
    expected = rgb * amount + 0.25 * (1 - amount)
    np.testing.assert_allclose(process(rgb, amount, pivot=0.25), expected, atol=1e-6)
