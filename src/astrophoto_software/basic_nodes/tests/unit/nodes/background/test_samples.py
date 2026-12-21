"""Check shared region masks, rejection methods, and background statistics."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.background.samples import (
    measure_region,
    measure_region_details,
    sample_level,
    subtract,
)


def test_existing_sampling_helpers_remain_unchanged():
    pixels = np.array([[-5.0, 1.0, np.nan], [3.0, 2.0, 4.0]], dtype=np.float32)
    assert sample_level(pixels, "mean") == pytest.approx(1.0)
    assert sample_level(pixels, "median") == 2.0
    adjusted = subtract(pixels, np.array([-4.0], dtype=np.float32), "median", 0.5, 0.25)
    np.testing.assert_allclose(adjusted, pixels + 2.25, equal_nan=True)


def test_common_finite_mask_and_statistics_are_shared_across_rgb_channels():
    rgb = np.array(
        [
            [[1.0, 2.0], [np.nan, 4.0], [9.0, 50.0]],
            [[10.0, 20.0], [np.inf, 40.0], [90.0, 60.0]],
            [[100.0, 200.0], [300.0, 400.0], [900.0, np.nan]],
        ],
        dtype=np.float32,
    )
    original = rgb.copy()

    means, mean_count = measure_region(rgb, method="none", statistic="mean")
    medians, median_count = measure_region(rgb, method="none")

    np.testing.assert_array_equal(means, [4.0, 40.0, 400.0])
    np.testing.assert_array_equal(medians, [3.0, 30.0, 300.0])
    assert means.shape == (3,)
    assert mean_count == median_count == 4
    np.testing.assert_array_equal(rgb, original)


def test_mono_statistics_and_common_mask_without_finite_pixels():
    mono = np.array([[1.0, 2.0, 100.0], [np.nan, 4.0, 5.0]], dtype=np.float32)
    means, count = measure_region(mono, method="none", statistic="mean")
    medians, median_count = measure_region(mono, method="none")

    assert means.shape == (1,)
    assert means[0] == pytest.approx(22.4)
    assert medians[0] == pytest.approx(4.0)
    assert count == median_count == 5

    rgb = np.ones((3, 2, 2), dtype=np.float32)
    rgb[1] = np.nan
    stats, invalid_count = measure_region(rgb)
    assert stats.shape == (3,)
    assert np.isnan(stats).all()
    assert invalid_count == 0


@pytest.mark.parametrize("channels", [1, 3])
def test_zero_mad_rejects_a_single_bright_pixel_through_the_common_mask(channels):
    background = np.array([2.0, 4.0, 8.0][:channels], dtype=np.float32)
    pixels = np.broadcast_to(background.reshape(channels, 1, 1), (channels, 8, 8)).copy()
    if channels == 1:
        pixels = pixels[0]
        pixels[3, 4] = 1000.0
    else:
        pixels[0, 3, 4] = 1000.0

    stats, count = measure_region(pixels)

    np.testing.assert_array_equal(stats, background.astype(np.float64))
    assert count == 63


def test_zero_iterations_disable_mad_clipping():
    pixels = np.array([1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 100.0], dtype=np.float32).reshape(2, 4)

    unclipped, unclipped_count = measure_region(pixels, method="mad", iterations=0)
    clipped, clipped_count = measure_region(pixels, method="mad", iterations=1)

    assert unclipped_count == 8
    assert clipped_count == 7
    assert unclipped[0] == clipped[0] == 1.0


def test_sigma_rejection_removes_an_extreme_and_uses_population_deviation():
    pixels = np.array([0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 100.0], dtype=np.float32).reshape(3, 3)

    stats, count = measure_region(pixels, method="sigma", statistic="mean")

    assert count == 8
    assert stats[0] == pytest.approx(3.5)


def test_percentile_rejection_uses_one_two_tailed_percentage_trim():
    pixels = np.arange(100, dtype=np.float32).reshape(10, 10)

    stats, count = measure_region(
        pixels,
        method="percentile",
        sigma_low=10.0,
        sigma_high=25.0,
        iterations=0,
    )

    assert count == 65
    assert stats[0] == pytest.approx(42.0)


def test_min_fraction_uses_retained_pixels_over_the_region_area():
    pixels = np.ones((2, 2), dtype=np.float32)
    pixels[0, 0] = np.nan

    accepted, accepted_count = measure_region(pixels, method="none", min_fraction=0.75)
    rejected, rejected_count = measure_region(pixels, method="none", min_fraction=0.8)

    np.testing.assert_array_equal(accepted, [1.0])
    assert accepted_count == 3
    assert np.isnan(rejected).all()
    assert rejected_count == 3


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"method": "median"}, "method"),
        ({"statistic": "mode"}, "statistic"),
        ({"iterations": -1}, "iterations"),
        ({"iterations": 1.5}, "iterations"),
        ({"sigma_low": -1.0}, "sigmas"),
        ({"sigma_high": np.inf}, "sigmas"),
        ({"method": "percentile", "sigma_low": 60.0, "sigma_high": 40.0}, "percentile"),
        ({"min_fraction": -0.1}, "fraction"),
        ({"min_fraction": np.nan}, "fraction"),
    ],
)
def test_invalid_measurement_parameters_are_rejected(kwargs, message):
    with pytest.raises(ValueError, match=message):
        measure_region(np.ones((2, 2), dtype=np.float32), **kwargs)


def test_invalid_input_rank_is_rejected():
    with pytest.raises(ValueError, match="2D image or CHW"):
        measure_region(np.ones(4, dtype=np.float32))


def test_independent_pixel_modes_keep_one_dimensional_rejection_masks():
    pixels = np.broadcast_to(np.array([1.0, 2.0, 3.0], dtype=np.float32)[:, None, None], (3, 8, 8)).copy()
    pixels[0, 0, 0] = np.nan
    pixels[1, 1, 1] = 1000.0

    levels, dispersion, valid = measure_region_details(
        pixels,
        method="mad",
        iterations=1,
        pixel_channel_mode="independent",
    )

    assert valid.tolist() == [63, 63, 64]
    np.testing.assert_allclose(levels, [1.0, 2.0, 3.0])
    np.testing.assert_allclose(dispersion, [0.0, 0.0, 0.0])


def test_shared_pixel_mode_uses_common_finite_mask():
    pixels = np.broadcast_to(np.array([1.0, 2.0, 3.0], dtype=np.float32)[:, None, None], (3, 4, 4)).copy()
    pixels[0, 0, 0] = np.nan

    linked_levels, _, linked_valid = measure_region_details(
        pixels,
        method="none",
        pixel_channel_mode="linked",
    )
    independent_levels, _, independent_valid = measure_region_details(
        pixels,
        method="none",
        pixel_channel_mode="independent",
    )

    assert linked_valid.tolist() == [15, 15, 15]
    assert independent_valid.tolist() == [15, 16, 16]
    np.testing.assert_allclose(linked_levels, [1.0, 2.0, 3.0])
    np.testing.assert_allclose(independent_levels, [1.0, 2.0, 3.0])


def test_unknown_pixel_channel_mode_is_rejected():
    with pytest.raises(ValueError, match="pixel channel mode"):
        measure_region_details(np.ones((2, 2), dtype=np.float32), pixel_channel_mode="mixed")
