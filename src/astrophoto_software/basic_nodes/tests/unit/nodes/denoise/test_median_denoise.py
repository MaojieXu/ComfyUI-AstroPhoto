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


def test_outlier_threshold_filters_relative_to_input_range():
    pixels = np.zeros((5, 5), dtype=np.float32)
    pixels[2, 2] = 10.0
    pixels[1, 1] = 1.0
    full = process(pixels, 1.0, radius=1, strength=1.0)
    assert full[2, 2] == 0.0
    assert full[1, 1] == 0.0

    relative = process(
        pixels,
        1.0,
        radius=1,
        strength=1.0,
        outlier_threshold=0.05,
        input_range=(0.0, 100.0),
    )
    assert relative[2, 2] == 0.0
    assert relative[1, 1] == 1.0

    narrow = process(
        pixels,
        1.0,
        radius=1,
        strength=1.0,
        outlier_threshold=0.05,
        input_range=(0.0, 10.0),
    )
    assert narrow[2, 2] == 0.0
    assert narrow[1, 1] == 0.0

    preserved = process(
        pixels,
        1.0,
        radius=1,
        strength=1.0,
        outlier_threshold=0.2,
        input_range=(0.0, 100.0),
    )
    np.testing.assert_array_equal(preserved, pixels)
