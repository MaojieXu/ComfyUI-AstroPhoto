"""Check the asinh stretch transfer function and clipping."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.stretch.asinh_stretch import process


@pytest.mark.parametrize("strength", [1.0, 2.2])
def test_transfer_curve(curve, strength):
    data = curve.clip(0, 1)
    actual = process(curve.copy(), strength=strength)
    np.testing.assert_allclose(actual, np.arcsinh(strength * data) / np.arcsinh(strength), atol=1e-6)
    assert (np.diff(actual) >= 0).all()


def test_uint16_scale_survives_conversion_to_float():
    samples = np.array([944, 1888, 32768, 65535], dtype=np.float32)
    actual = process(samples, strength=0.1, input_range=(0.0, 65535.0))
    expected = np.arcsinh(0.1 * samples / 65535) / np.arcsinh(0.1)
    np.testing.assert_allclose(actual, expected, atol=1e-6)
    assert 0 < actual[0] < actual[1] < actual[2] < actual[3]


def test_black_point_remaps_unsigned_background_before_stretch():
    samples = np.array([0, 1000, 1500, 65535], dtype=np.float32)
    actual = process(samples, strength=10, black_point=1000 / 65535, input_range=(0.0, 65535.0))
    expected = np.arcsinh(10 * np.array([0, 0, 500 / 64535, 1])) / np.arcsinh(10)
    np.testing.assert_allclose(actual, expected, atol=1e-6)


def test_midtone_brightens_dark_signal_and_preserves_black_and_white():
    samples = np.array([0, 655, 944, 1500, 65535], dtype=np.float32)
    options = {"strength": 100, "black_point": 655 / 65535, "input_range": (0.0, 65535.0)}
    baseline = process(samples, **options)
    actual = process(samples, midtone=0.2, **options)
    np.testing.assert_allclose(actual[[0, 1, -1]], [0, 0, 1], atol=1e-6)
    assert np.all(actual[2:4] > baseline[2:4])
    assert np.all(np.diff(actual) >= 0)
