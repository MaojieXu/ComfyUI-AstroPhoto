"""Verify bilateral denoise on a noisy edge and an isolated bright pixel."""

import numpy as np

from astrophoto_software.basic_nodes.nodes.denoise.bilateral_denoise import process


def _estimated_sigma(plane):
    differences = np.concatenate((np.diff(plane, axis=0).ravel(), np.diff(plane, axis=1).ravel()))
    return float(np.median(np.abs(differences)) / (0.6744897501960817 * np.sqrt(2.0)))


def test_effect_and_spatial_scale(noisy):
    def apply(scale, radius):
        return process(noisy, scale, sigma_spatial=radius, sigma_color=0.02, strength=0.7)

    actual = apply(1.0, 1)
    assert actual[20, 32] - actual[20, 31] > 0.5
    assert actual[5:25, 5:25].var() < noisy[5:25, 5:25].var()
    np.testing.assert_allclose(apply(0.5, 2), actual, atol=1e-6)
    assert not np.allclose(actual, apply(1.0, 2))


def test_sigma_color_relative_and_physical_units(noisy):
    pixels = noisy * 100
    relative = process(
        pixels,
        1.0,
        sigma_color=0.05,
        sigma_spatial=1.0,
        strength=0.7,
        sigma_color_mode="relative",
        input_range=(0.0, 100.0),
    )
    physical = process(
        pixels,
        1.0,
        sigma_color=5.0,
        sigma_spatial=1.0,
        strength=0.7,
        sigma_color_mode="physical",
        input_range=(0.0, 1.0),
    )
    small = process(
        pixels,
        1.0,
        sigma_color=0.05,
        sigma_spatial=1.0,
        strength=0.7,
        sigma_color_mode="physical",
    )
    np.testing.assert_allclose(relative, physical, atol=1e-6)
    assert not np.allclose(relative, small)


def test_noise_estimate_uses_each_plane(noisy):
    planes = np.stack([noisy, noisy * 5.0])
    estimated = process(
        planes,
        1.0,
        sigma_color=0.01,
        sigma_spatial=1.0,
        strength=0.7,
        sigma_color_mode="estimated",
    )
    expected = np.stack(
        [
            process(
                plane,
                1.0,
                sigma_color=_estimated_sigma(plane),
                sigma_spatial=1.0,
                strength=0.7,
                sigma_color_mode="physical",
            )
            for plane in planes
        ]
    )
    np.testing.assert_allclose(estimated, expected, atol=1e-6)


def test_noise_estimate_leaves_constant_plane_unchanged():
    pixels = np.full((8, 8), 3.0, dtype=np.float32)
    result = process(
        pixels,
        1.0,
        sigma_color=0.05,
        sigma_spatial=1.0,
        strength=0.7,
        sigma_color_mode="estimated",
    )
    np.testing.assert_array_equal(result, pixels)
