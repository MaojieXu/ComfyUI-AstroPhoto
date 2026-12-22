"""Verify image calibration arithmetic, validation, and CFA preservation."""

import numpy as np
import pytest
from astropy.io import fits

from astrophoto.node_sdk import NodeContext
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.calibration import image_calibration
from astrophoto_software.basic_nodes.nodes.calibration.image_calibration import calibrate


def test_light_subtracts_bias_only_when_dark_does_not_contain_it():
    image = np.array([[12.0, 18.0], [24.0, 30.0]], dtype=np.float32)
    bias = np.array([[1.0, 1.0], [1.0, 1.0]], dtype=np.float32)
    dark = np.array([[2.0, 2.0], [2.0, 2.0]], dtype=np.float32)

    contained = calibrate(image, master_dark=dark)
    np.testing.assert_array_equal(contained, image - dark)
    with pytest.raises(ValueError, match="rejects master_bias with master_dark"):
        calibrate(image, master_bias=bias, master_dark=dark, dark_contains_bias=True)

    separate = calibrate(image, master_bias=bias, master_dark=dark, dark_contains_bias=False)
    np.testing.assert_array_equal(separate, image - bias - dark)


def test_flat_division_uses_global_finite_positive_median_and_keeps_signed_values():
    image = np.full((3, 2, 2), 11.0, dtype=np.float32)
    image[0, 0, 0] = -11.0
    flat = np.array(
        [
            [[1.0, 2.0], [3.0, 4.0]],
            [[5.0, 6.0], [7.0, 8.0]],
            [[9.0, 10.0], [-5.0, np.nan]],
        ],
        dtype=np.float32,
    )

    result = calibrate(image, master_flat=flat)
    expected = np.full(image.shape, np.nan, dtype=np.float32)
    valid = np.isfinite(flat) & (flat > 0.0)
    expected[valid] = image[valid] / (flat[valid] / np.float32(5.5))
    assert result.dtype == np.float32
    np.testing.assert_allclose(result, expected, rtol=1e-6, atol=1e-6, equal_nan=True)
    assert result[0, 0, 0] < 0.0


def test_master_flat_without_finite_positive_pixels_raises():
    flat = np.array([[0.0, -1.0], [np.nan, np.inf]], dtype=np.float32)
    with pytest.raises(ValueError, match="finite positive pixel"):
        calibrate(np.ones((2, 2), dtype=np.float32), master_flat=flat)


def test_flat_calibration_subtracts_bias_or_dark_flat_without_rescaling():
    image = np.array([[-10.0, 20.0], [30.0, 50.0]], dtype=np.float32)
    bias = np.full((2, 2), 2.0, dtype=np.float32)
    dark_flat = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)

    by_bias = calibrate(image, calibration_type="flat", master_bias=bias)
    np.testing.assert_array_equal(by_bias, image - bias)

    by_dark_flat = calibrate(image, calibration_type="flat", master_dark_flat=dark_flat)
    np.testing.assert_array_equal(by_dark_flat, image - dark_flat)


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
def test_rejects_invalid_mode_connections(arguments, message):
    image = np.ones((2, 2), dtype=np.float32)
    values = {name: image if isinstance(value, bool) else value for name, value in arguments.items()}
    with pytest.raises(ValueError, match=message):
        calibrate(image, **values)


def test_rejects_unknown_mode_and_mismatched_shapes():
    image = np.ones((2, 2), dtype=np.float32)
    with pytest.raises(ValueError, match="Unknown Image Calibration type"):
        calibrate(image, calibration_type="bias", master_bias=image)
    with pytest.raises(ValueError, match="master_flat shape"):
        calibrate(image, master_flat=np.ones((3, 3), dtype=np.float32))
    with pytest.raises(ValueError, match="master_bias shape"):
        calibrate(image, calibration_type="flat", master_bias=np.ones((2, 3), dtype=np.float32))


def test_execute_preserves_bayer_mosaic_and_header(tmp_path):
    image = np.array([[10.0, 20.0], [30.0, 40.0]], dtype=np.float32)
    bias = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float32)
    image_path = tmp_path / "cfa.fits"
    bias_path = tmp_path / "bias.fits"
    output_path = tmp_path / "result.fits"
    fits.writeto(image_path, image, fits.Header({"BAYERPAT": "RGGB", "EXPTIME": 120}))
    fits.writeto(bias_path, bias)
    ctx = NodeContext(
        {
            image_calibration.IMAGE: image_path,
            image_calibration.MASTER_BIAS: bias_path,
            image_calibration.MASTER_DARK: None,
            image_calibration.MASTER_FLAT: None,
            image_calibration.MASTER_DARK_FLAT: None,
            image_calibration.CALIBRATION_TYPE: "flat",
            image_calibration.DARK_CONTAINS_BIAS: True,
        },
        {image_calibration.RESULT: (output_path,)},
        BasicNodesEnvironment(),
        lambda: None,
        input_sizes={
            image_calibration.IMAGE: (2, 2),
            image_calibration.MASTER_BIAS: (2, 2),
        },
    )

    ctx.input_sizes[image_calibration.MASTER_BIAS] = (3, 2)
    with pytest.raises(ValueError, match="dimensions"):
        image_calibration.execute(ctx)
    ctx.input_sizes[image_calibration.MASTER_BIAS] = (2, 2)
    image_calibration.execute(ctx)

    result, header = fits.getdata(output_path, header=True)
    np.testing.assert_array_equal(result, image - bias)
    assert header["BAYERPAT"] == "RGGB"
    assert header["EXPTIME"] == 120
    assert header["BITPIX"] == -32
