"""Verify image calibration arithmetic, validation, and invalid-flat handling."""

import numpy as np
import pytest

from astrophoto_software.basic_nodes.nodes.calibration.image_calibration import calibrate


def test_light_calibration_matches_hand_calculation():
    image = np.array([[10.0, 20.0], [30.0, 40.0]], dtype=np.float32)
    bias = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)
    dark = np.array([[2.0, 1.0], [0.0, 1.0]], dtype=np.float32)
    flat = np.array([[1.0, 2.0], [2.0, 3.0]], dtype=np.float32)

    result = calibrate(
        image,
        calibration_type="light",
        master_bias=bias,
        master_dark=dark,
        master_flat=flat,
        dark_contains_bias=False,
        flat_normalization="median",
        output_offset=0.25,
    )
    expected = (image - bias - dark) / (flat / 2.0) + 0.25
    assert result.dtype == np.float32
    np.testing.assert_allclose(result, expected, atol=1e-5)


def test_dark_containing_bias_rejects_an_extra_bias_and_separate_dark_subtracts_both():
    image = np.array([[12.0, 18.0], [24.0, 30.0]], dtype=np.float32)
    bias = np.array([[1.0, 1.0], [1.0, 1.0]], dtype=np.float32)
    dark = np.array([[2.0, 2.0], [2.0, 2.0]], dtype=np.float32)

    contained = calibrate(image, master_dark=dark, dark_contains_bias=True)
    np.testing.assert_array_equal(contained, image - dark)
    with pytest.raises(ValueError, match="rejects master_bias with master_dark"):
        calibrate(image, master_bias=bias, master_dark=dark, dark_contains_bias=True)

    separate = calibrate(
        image,
        master_bias=bias,
        master_dark=dark,
        dark_contains_bias=False,
    )
    np.testing.assert_array_equal(separate, image - bias - dark)


def test_flat_normalization_uses_one_common_scalar_across_channels():
    image = np.full((3, 2, 2), 50.0, dtype=np.float32)
    flat = np.array(
        [
            [[1.0, 2.0], [3.0, 4.0]],
            [[10.0, 20.0], [30.0, 40.0]],
            [[100.0, 200.0], [300.0, 400.0]],
        ],
        dtype=np.float32,
    )
    median = calibrate(image, master_flat=flat, flat_normalization="median")
    np.testing.assert_allclose(median, 50.0 / (flat / 25.0), atol=1e-5)

    mean = calibrate(image, master_flat=flat, flat_normalization="mean")
    np.testing.assert_allclose(mean, 50.0 / (flat / 92.5), atol=1e-5)

    unnormalized = calibrate(image, master_flat=flat, flat_normalization="none")
    np.testing.assert_allclose(unnormalized, 50.0 / flat, atol=1e-5)


def test_light_preserves_negative_results_and_rejects_nonpositive_flat_denominators():
    image = np.array([[5.0, 2.0], [3.0, 4.0]], dtype=np.float32)
    bias = np.array([[1.0, 0.0], [0.0, 0.0]], dtype=np.float32)
    flat = np.array([[1.0, 0.0], [-1.0, 2.0]], dtype=np.float32)

    result = calibrate(
        image,
        master_bias=bias,
        master_flat=flat,
        flat_normalization="none",
    )
    np.testing.assert_allclose(result, [[4.0, np.nan], [np.nan, 2.0]], equal_nan=True)

    negative_result = calibrate(image - 10.0, master_bias=bias)
    assert negative_result.min() < 0


def test_flat_statistics_use_only_finite_positive_pixels():
    image = np.full((2, 2), 6.0, dtype=np.float32)
    flat = np.array([[1.0, 2.0], [-100.0, np.nan]], dtype=np.float32)
    result = calibrate(image, master_flat=flat, flat_normalization="median")
    np.testing.assert_allclose(result, [[9.0, 4.5], [np.nan, np.nan]], equal_nan=True)


def test_master_flat_without_finite_positive_pixels_makes_all_pixels_nan():
    image = np.ones((2, 2), dtype=np.float32)
    flat = np.array([[0.0, -1.0], [-2.0, -3.0]], dtype=np.float32)
    result = calibrate(image, master_flat=flat, flat_normalization="median")
    assert np.isnan(result).all()


def test_flat_calibration_subtracts_bias_or_dark_flat_with_optional_normalization():
    image = np.array([[10.0, 20.0], [30.0, 50.0]], dtype=np.float32)
    bias = np.array([[2.0, 2.0], [2.0, 2.0]], dtype=np.float32)
    dark_flat = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)

    raw_bias = calibrate(image, calibration_type="flat", master_bias=bias)
    np.testing.assert_array_equal(raw_bias, image - bias)

    median = calibrate(
        image,
        calibration_type="flat",
        master_bias=bias,
        normalize_flat_output=True,
        flat_normalization="median",
    )
    calibrated = image - bias
    np.testing.assert_allclose(median, calibrated / np.median(calibrated), atol=1e-5)

    mean = calibrate(
        image,
        calibration_type="flat",
        master_dark_flat=dark_flat,
        normalize_flat_output=True,
        flat_normalization="mean",
    )
    calibrated = image - dark_flat
    np.testing.assert_allclose(mean, calibrated / np.mean(calibrated), atol=1e-5)

    unchanged = calibrate(
        image,
        calibration_type="flat",
        master_bias=bias,
        normalize_flat_output=True,
        flat_normalization="none",
    )
    np.testing.assert_array_equal(unchanged, image - bias)

    negative = calibrate(
        np.array([[-10.0, 20.0], [30.0, 40.0]], dtype=np.float32),
        calibration_type="flat",
        master_bias=np.ones((2, 2), dtype=np.float32),
        normalize_flat_output=True,
        flat_normalization="median",
    )
    assert negative[0, 0] < 0
    np.testing.assert_allclose(negative, [[-11.0 / 29.0, 19.0 / 29.0], [1.0, 39.0 / 29.0]], atol=1e-5)


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"calibration_type": "light"}, "requires at least one calibration master"),
        ({"calibration_type": "light", "master_dark_flat": True}, "does not accept master_dark_flat"),
        ({"calibration_type": "flat"}, "requires master_bias or master_dark_flat"),
        ({"calibration_type": "flat", "master_dark": True}, "does not accept master_dark"),
        ({"calibration_type": "flat", "master_flat": True}, "does not accept master_flat"),
        (
            {"calibration_type": "flat", "master_bias": True, "master_dark_flat": True},
            "either master_bias or master_dark_flat",
        ),
    ],
)
def test_rejects_invalid_mode_connections_and_missing_references(arguments, message):
    image = np.ones((2, 2), dtype=np.float32)
    values = {name: image if isinstance(value, bool) else value for name, value in arguments.items()}
    with pytest.raises(ValueError, match=message):
        calibrate(image, **values)


def test_rejects_unknown_options_and_mismatched_shapes():
    image = np.ones((2, 2), dtype=np.float32)
    with pytest.raises(ValueError, match="Unknown Image Calibration type"):
        calibrate(image, calibration_type="bias", master_bias=image)
    with pytest.raises(ValueError, match="Unsupported Image Calibration flat normalization"):
        calibrate(image, master_bias=image, flat_normalization="mode")
    with pytest.raises(ValueError, match="master_flat shape"):
        calibrate(image, master_flat=np.ones((3, 3), dtype=np.float32))
    with pytest.raises(ValueError, match="master_bias shape"):
        calibrate(image, calibration_type="flat", master_bias=np.ones((2, 3), dtype=np.float32))
