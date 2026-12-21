"""Verify unsharp mask on a noisy edge and an isolated bright pixel."""

import numpy as np

from astrophoto_software.basic_nodes.nodes.sharpen.unsharp_mask import process


def test_effect_and_spatial_scale(noisy):
    def apply(scale, radius):
        return process(noisy, scale, radius=radius, amount=1.0, threshold=0.0)

    actual = apply(1.0, 1)
    assert actual[40, 15] > 1
    assert actual[20, 40] - actual[20, 20] > 0.4
    np.testing.assert_array_equal(process(noisy, 1.0, radius=1, amount=1.0, threshold=1.0), noisy)
    np.testing.assert_allclose(apply(0.5, 2), actual, atol=1e-6)
    assert not np.allclose(actual, apply(1.0, 2))


def test_threshold_units_scale_with_input_range(noisy):
    pixels = noisy * 100
    relative = process(
        pixels,
        1.0,
        radius=1.0,
        amount=1.0,
        threshold=0.02,
        threshold_unit="relative",
        input_range=(0.0, 100.0),
    )
    physical = process(
        pixels,
        1.0,
        radius=1.0,
        amount=1.0,
        threshold=2.0,
        threshold_unit="physical",
        input_range=(0.0, 1.0),
    )
    narrow = process(
        pixels,
        1.0,
        radius=1.0,
        amount=1.0,
        threshold=0.02,
        threshold_unit="relative",
        input_range=(0.0, 1.0),
    )
    np.testing.assert_allclose(relative, physical, atol=1e-5)
    assert not np.allclose(relative, narrow)


def test_shadow_and_highlight_protection():
    pixels = np.zeros((9, 9), dtype=np.float32)
    pixels[:, 5:] = 1.0
    plain = process(pixels, 1.0, radius=1.0, amount=1.0, threshold=0.0)
    shadow = process(
        pixels,
        1.0,
        radius=1.0,
        amount=1.0,
        threshold=0.0,
        shadow_protection=1.0,
    )
    highlight = process(
        pixels,
        1.0,
        radius=1.0,
        amount=1.0,
        threshold=0.0,
        highlight_protection=1.0,
    )
    np.testing.assert_allclose(shadow[4, 4], pixels[4, 4])
    np.testing.assert_allclose(shadow[4, 5], plain[4, 5])
    np.testing.assert_allclose(highlight[4, 4], plain[4, 4])
    np.testing.assert_allclose(highlight[4, 5], pixels[4, 5])


def test_max_correction_caps_each_pixel_delta():
    pixels = np.zeros((9, 9), dtype=np.float32)
    pixels[:, 5:] = 1.0
    uncapped = process(pixels, 1.0, radius=1.0, amount=4.0, threshold=0.0)
    limited = process(
        pixels,
        1.0,
        radius=1.0,
        amount=4.0,
        threshold=0.0,
        max_correction=0.05,
    )
    assert np.abs(uncapped - pixels).max() > 0.05
    np.testing.assert_allclose(np.abs(limited - pixels).max(), 0.05, atol=1e-6)
