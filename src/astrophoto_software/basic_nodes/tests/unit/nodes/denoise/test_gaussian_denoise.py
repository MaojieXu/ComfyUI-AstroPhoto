"""Verify Gaussian denoise on a noisy edge and an isolated bright pixel."""

import numpy as np

from astrophoto_software.basic_nodes.nodes.denoise.gaussian_denoise import process


def test_effect_and_spatial_scale(noisy):
    def apply(scale, radius):
        return process(noisy, scale, sigma=radius, strength=0.5)

    actual = apply(1.0, 1)
    assert actual[5:25, 5:25].var() < noisy[5:25, 5:25].var()
    assert actual[20, 40] - actual[20, 20] > 0.4
    np.testing.assert_allclose(apply(0.5, 2), actual, atol=1e-6)
    assert not np.allclose(actual, apply(1.0, 2))


def test_boundary_mode_changes_edge_behavior():
    pixels = np.arange(25, dtype=np.float32).reshape(5, 5)
    default = process(pixels, 1.0, sigma=1.0, strength=1.0)
    reflected = process(pixels, 1.0, sigma=1.0, strength=1.0, boundary_mode="reflect")
    nearest = process(pixels, 1.0, sigma=1.0, strength=1.0, boundary_mode="nearest")
    constant = process(pixels, 1.0, sigma=1.0, strength=1.0, boundary_mode="constant")
    np.testing.assert_allclose(default, reflected)
    assert not np.allclose(reflected, nearest)
    assert not np.allclose(reflected, constant)


def test_highlight_protection_fades_relative_to_input_range():
    pixels = np.zeros((9, 9), dtype=np.float32)
    pixels[:, 5:] = 50.0
    plain = process(pixels, 1.0, sigma=1.0, strength=1.0, input_range=(0.0, 100.0))
    protected = process(
        pixels,
        1.0,
        sigma=1.0,
        strength=1.0,
        highlight_protection=1.0,
        input_range=(0.0, 100.0),
    )
    np.testing.assert_allclose(protected[4, 4], plain[4, 4])
    np.testing.assert_allclose(protected[4, 5], 50.0 + 0.5 * (plain[4, 5] - 50.0), atol=1e-5)
    assert not np.allclose(protected, plain)
