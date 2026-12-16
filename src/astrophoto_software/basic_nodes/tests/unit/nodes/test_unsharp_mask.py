"""Verify unsharp mask on a noisy edge and an isolated bright pixel."""

import numpy as np

from astrophoto_software.basic_nodes.nodes.unsharp_mask import process


def test_effect_and_spatial_scale(noisy):
    def apply(scale, r):
        return process(noisy, scale, radius=r, amount=1., threshold=0.)

    actual = apply(1., 1)
    assert actual[40, 15] > 1
    assert actual[20, 40] - actual[20, 20] > 0.4
    np.testing.assert_array_equal(process(noisy, 1., radius=1, amount=1., threshold=1.), noisy)
    np.testing.assert_allclose(apply(0.5, 2), actual, atol=1e-6)
    assert not np.allclose(actual, apply(1., 2))
