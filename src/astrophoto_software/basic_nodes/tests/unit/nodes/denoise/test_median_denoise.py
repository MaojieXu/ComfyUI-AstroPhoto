"""Verify median denoise on a noisy edge and an isolated bright pixel."""

import numpy as np

from astrophoto_software.basic_nodes.nodes.denoise.median_denoise import process


def test_effect_and_spatial_scale(noisy):
    def apply(scale, radius):
        return process(noisy, scale, radius=radius, strength=1.0)

    actual = apply(1.0, 1)
    assert actual[40, 15] < 0.2
    assert actual[5:25, 5:25].var() < noisy[5:25, 5:25].var()
    assert actual[20, 40] - actual[20, 20] > 0.4
    np.testing.assert_allclose(apply(0.5, 2), actual, atol=1e-6)
    assert not np.allclose(actual, apply(1.0, 2))
