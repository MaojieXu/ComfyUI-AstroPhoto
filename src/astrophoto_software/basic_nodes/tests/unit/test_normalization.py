"""Check shared range resolution, normalization, and relative conversions."""

import numpy as np
import pytest

from astrophoto.node_sdk import Input, NodeContext, Text
from astrophoto_software.basic_nodes import normalization
from astrophoto_software.basic_nodes.environment import write
from astrophoto_software.basic_nodes.normalization import image_range, normalize, relative_value, resolve_range


def test_preview_percentiles_sample_original_codes_in_working_units(tmp_path, monkeypatch):
    monkeypatch.setattr(normalization, "_SAMPLE_LIMIT", 4)
    raw = np.arange(16, dtype=np.uint16).reshape(4, 4) * 4000
    path = tmp_path / "original.fits"
    write(path, raw)
    image = Input.image("image", label=Text("Image", "图像"))
    ctx = NodeContext({}, {}, None, 1, lambda: None, range_sources={image: path})
    reduced = np.zeros((2, 2), dtype=np.float32)
    observed = image_range(ctx, image, reduced, "percentile", lower=25, upper=75)
    np.testing.assert_allclose(observed, np.array([15000, 45000]) / 65535, rtol=1e-6)


def test_input_range_prefers_supplied_bounds():
    pixels = np.array([10.0, 20.0], dtype=np.float32)
    assert resolve_range(pixels, (-5.0, 5.0)) == (-5.0, 5.0)


def test_input_range_uses_unit_range_for_finite_values_in_unit_interval():
    pixels = np.array([0.0, np.nan, 0.25, 1.0, np.inf], dtype=np.float32)
    assert resolve_range(pixels, None) == (0.0, 1.0)


def test_input_range_falls_back_to_minmax_outside_unit_interval():
    pixels = np.array([-2.0, 0.5, 7.0, np.nan], dtype=np.float32)
    assert resolve_range(pixels, None) == (-2.0, 7.0)


def test_minmax_ignores_nonfinite_pixels_and_collapses_rgb_jointly():
    pixels = np.array(
        [
            [[1.0, np.nan], [3.0, 4.0]],
            [[-2.0, np.inf], [5.0, np.nan]],
        ],
        dtype=np.float32,
    )
    assert resolve_range(pixels, None, "minmax") == (-2.0, 5.0)


def test_percentile_uses_finite_pixels_jointly_and_does_not_modify_input():
    pixels = np.linspace(0.0, 100.0, 1000, dtype=np.float32).reshape(2, 500)
    pixels[0, 0] = np.nan
    original = pixels.copy()
    low, high = resolve_range(pixels, None, "percentile", lower=10.0, upper=90.0)
    expected_low, expected_high = np.quantile(pixels[np.isfinite(pixels)], [0.1, 0.9])
    assert low == pytest.approx(expected_low)
    assert high == pytest.approx(expected_high)
    np.testing.assert_array_equal(pixels, original)


@pytest.mark.parametrize("mode", ["input", "minmax", "percentile"])
def test_constant_finite_image_resolves_nonzero_span(mode):
    pixels = np.full((2, 3), 4.0, dtype=np.float32)
    low, high = resolve_range(pixels, None, mode)
    assert low == 4.0
    assert high > low
    result = normalize(pixels, (low, high))
    np.testing.assert_array_equal(result, 0.0)


def test_percentile_collapse_falls_back_to_finite_minmax():
    pixels = np.array([0.0] * 100 + [10.0], dtype=np.float32)
    assert resolve_range(pixels, None, "percentile", lower=10.0, upper=90.0) == (0.0, 10.0)


def test_percentile_uses_bounded_deterministic_uniform_sample(monkeypatch):
    pixels = np.arange(1_200_000, dtype=np.float32)
    sizes = []
    observed = []
    quantile = np.quantile

    def record(values, q, **kwargs):
        sizes.append(values.size)
        observed.append(values.copy())
        return quantile(values, q, **kwargs)

    monkeypatch.setattr("astrophoto_software.basic_nodes.normalization.np.quantile", record)
    first = resolve_range(pixels, None, "percentile", lower=10.0, upper=90.0)
    second = resolve_range(pixels, None, "percentile", lower=10.0, upper=90.0)
    assert first == second
    assert max(sizes) == 1_000_000
    np.testing.assert_array_equal(observed[0], observed[1])


def test_percentile_samples_noncontiguous_large_input():
    base = np.arange(2_400_000, dtype=np.float32).reshape(2, 1_200_000)
    pixels = base[:, ::2]
    low, high = resolve_range(pixels, None, "percentile", lower=0.0, upper=100.0)
    assert low == 0.0
    assert high == pytest.approx(2_399_998.0)


def test_manual_range():
    pixels = np.ones((2, 2), dtype=np.float32)
    assert resolve_range(pixels, None, "manual", manual=(-2.0, 6.0)) == (-2.0, 6.0)


@pytest.mark.parametrize(
    "pixels",
    [
        np.full((2, 2), np.nan, dtype=np.float32),
        np.array([np.inf, -np.inf], dtype=np.float32),
    ],
)
@pytest.mark.parametrize("mode", ["input", "minmax", "percentile"])
def test_range_requires_at_least_one_finite_pixel(pixels, mode):
    with pytest.raises(ValueError, match="finite"):
        resolve_range(pixels, None, mode)


@pytest.mark.parametrize(
    "bounds",
    [
        (1.0, 1.0),
        (2.0, 1.0),
        (np.nan, 1.0),
        (0.0, np.inf),
    ],
)
def test_invalid_bounds_are_rejected(bounds):
    pixels = np.array([0.0, 1.0], dtype=np.float32)
    with pytest.raises(ValueError, match="bounds"):
        resolve_range(pixels, bounds)
    with pytest.raises(ValueError, match="bounds"):
        resolve_range(pixels, None, "manual", manual=bounds)
    with pytest.raises(ValueError, match="bounds"):
        normalize(pixels, bounds)
    with pytest.raises(ValueError, match="bounds"):
        relative_value(0.5, bounds)


@pytest.mark.parametrize(
    ("lower", "upper"),
    [
        (-0.1, 99.0),
        (10.0, 10.0),
        (90.0, 10.0),
        (0.0, 100.1),
        (np.nan, 99.0),
    ],
)
def test_invalid_percentile_bounds_are_rejected(lower, upper):
    pixels = np.arange(5, dtype=np.float32)
    with pytest.raises(ValueError, match="percentile"):
        resolve_range(pixels, None, "percentile", lower=lower, upper=upper)


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError, match="mode"):
        resolve_range(np.zeros(2, dtype=np.float32), None, "automatic")


def test_normalize_does_not_clip_or_modify_input():
    pixels = np.array([-2.0, 0.0, 0.5, 1.0, 2.0, np.nan], dtype=np.float32)
    original = pixels.copy()
    result = normalize(pixels, (0.0, 1.0))
    np.testing.assert_array_equal(result[:-1], [-2.0, 0.0, 0.5, 1.0, 2.0])
    assert np.isnan(result[-1])
    assert result.dtype == np.float32
    np.testing.assert_array_equal(pixels, original)


def test_normalize_uses_requested_bounds():
    pixels = np.array([-4.0, 4.0, 12.0], dtype=np.float32)
    np.testing.assert_allclose(normalize(pixels, (-4.0, 12.0)), [0.0, 0.5, 1.0])


def test_relative_value_maps_levels_and_deltas():
    bounds = (-4.0, 12.0)
    assert relative_value(0.25, bounds) == pytest.approx(-4.0 + 0.25 * 16.0)
    assert relative_value(0.25, bounds, delta=True) == pytest.approx(0.25 * 16.0)
