"""Check shared stretch remapping, highlight protection, and midtone transfer."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.stretch.controls import apply_midtone, protect_highlights, remap


def test_remap_maps_normalized_points_without_clipping():
    pixels = np.array([-1.0, 0.2, 0.5, 0.8, 2.0], dtype=np.float32)
    actual = remap(pixels, 0.2, 0.8)
    np.testing.assert_allclose(actual, [-2.0, 0.0, 0.5, 1.0, 3.0], atol=1e-6)


@pytest.mark.parametrize(
    ("black", "white"),
    [(0.5, 0.5), (0.6, 0.4), (np.nan, 1.0), (0.0, np.inf)],
)
def test_remap_rejects_invalid_black_white_points(black, white):
    with pytest.raises(ValueError, match="points"):
        remap(np.zeros(2, dtype=np.float32), black, white)


def test_zero_highlight_protection_is_the_legacy_hard_clip():
    pixels = np.array([-0.5, 0.25, 1.0, 2.0, np.inf], dtype=np.float32)
    actual = protect_highlights(pixels, 0.0)
    np.testing.assert_array_equal(actual, [0.0, 0.25, 1.0, 1.0, 1.0])


def test_highlight_protection_is_continuous_monotonic_and_bounded():
    knee = 0.6
    amount = 1.0 - knee
    left = np.nextafter(np.float32(knee), np.float32(0.0))
    right = np.nextafter(np.float32(knee), np.float32(1.0))
    pixels = np.array([left, right, 1.0, 2.0, 10.0, 100.0], dtype=np.float32)
    actual = protect_highlights(pixels, amount)
    assert actual[0] == pytest.approx(knee, abs=1e-6)
    assert actual[1] == pytest.approx(knee, abs=1e-6)
    assert np.all((actual >= 0.0) & (actual < 1.0))
    assert (np.diff(actual) > 0.0).all()
    assert actual[2] == pytest.approx(0.8)
    expected_last = knee + amount * (1.0 - 1.0 / (1.0 + (100.0 - knee) / amount))
    assert actual[-1] == pytest.approx(expected_last, abs=1e-6)


def test_full_highlight_protection_uses_a_smooth_shoulder():
    pixels = np.array([0.0, 1.0, 3.0, 100.0], dtype=np.float32)
    actual = protect_highlights(pixels, 1.0)
    np.testing.assert_allclose(actual, pixels / (1.0 + pixels), atol=1e-6)


def test_midtone_leaves_half_unchanged_and_preserves_endpoints():
    pixels = np.array([0.0, 0.25, 0.5, 0.75, 1.0], dtype=np.float32)
    np.testing.assert_array_equal(apply_midtone(pixels, 0.5), pixels)
    adjusted = apply_midtone(pixels, 0.2)
    assert adjusted[0] == 0.0
    assert adjusted[-1] == pytest.approx(1.0)
    assert adjusted[2] == pytest.approx(0.8)
    assert (np.diff(adjusted) > 0.0).all()


@pytest.mark.parametrize("amount", [-0.1, 1.1, np.nan])
def test_highlight_protection_rejects_out_of_range_amounts(amount):
    with pytest.raises(ValueError, match="between 0 and 1"):
        protect_highlights(np.ones(2, dtype=np.float32), amount)


@pytest.mark.parametrize("midtone", [0.0, 1.0, -0.1, np.nan])
def test_midtone_rejects_out_of_range_values(midtone):
    with pytest.raises(ValueError, match="between 0 and 1"):
        apply_midtone(np.ones(2, dtype=np.float32), midtone)
