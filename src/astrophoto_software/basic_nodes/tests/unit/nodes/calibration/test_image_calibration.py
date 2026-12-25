"""Verify image calibration arithmetic, validation, and CFA preservation."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import NodeExecutionContext
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.calibration import image_calibration
from astrophoto_software.basic_nodes.nodes.calibration.image_calibration import (
    apply_image_calibration,
)


def test_light_subtracts_bias_only_when_dark_does_not_contain_it():
    """Subtract bias only when a light master dark does not already contain it."""
    source_image_pixels = numpy.array(
        [[12.0, 18.0], [24.0, 30.0]], dtype=numpy.float32
    )
    master_bias_pixels = numpy.array(
        [[1.0, 1.0], [1.0, 1.0]], dtype=numpy.float32
    )
    master_dark_pixels = numpy.array(
        [[2.0, 2.0], [2.0, 2.0]], dtype=numpy.float32
    )

    contained_calibrated_pixels = apply_image_calibration(
        source_image_pixels, master_dark_pixels=master_dark_pixels
    )
    numpy.testing.assert_array_equal(
        contained_calibrated_pixels,
        source_image_pixels - master_dark_pixels,
    )
    with pytest.raises(ValueError, match="rejects master_bias with master_dark"):
        apply_image_calibration(
            source_image_pixels,
            master_bias_pixels=master_bias_pixels,
            master_dark_pixels=master_dark_pixels,
            has_master_dark_bias=True,
        )

    separate_calibrated_pixels = apply_image_calibration(
        source_image_pixels,
        master_bias_pixels=master_bias_pixels,
        master_dark_pixels=master_dark_pixels,
        has_master_dark_bias=False,
    )
    numpy.testing.assert_array_equal(
        separate_calibrated_pixels,
        source_image_pixels - master_bias_pixels - master_dark_pixels,
    )


def test_flat_division_uses_global_finite_positive_median_and_keeps_signed_values():
    """Normalize a flat by its global positive median without clipping signed samples."""
    source_image_pixels = numpy.full(
        (3, 2, 2), 11.0, dtype=numpy.float32
    )
    source_image_pixels[0, 0, 0] = -11.0
    master_flat_pixels = numpy.array(
        [
            [[1.0, 2.0], [3.0, 4.0]],
            [[5.0, 6.0], [7.0, 8.0]],
            [[9.0, 10.0], [-5.0, numpy.nan]],
        ],
        dtype=numpy.float32,
    )

    flat_calibrated_pixels = apply_image_calibration(
        source_image_pixels, master_flat_pixels=master_flat_pixels
    )
    expected_calibrated_pixels = numpy.full(
        source_image_pixels.shape, numpy.nan, dtype=numpy.float32
    )
    valid_flat_mask = numpy.isfinite(master_flat_pixels) & (
        master_flat_pixels > 0.0
    )
    expected_calibrated_pixels[valid_flat_mask] = source_image_pixels[
        valid_flat_mask
    ] / (master_flat_pixels[valid_flat_mask] / numpy.float32(5.5))
    assert flat_calibrated_pixels.dtype == numpy.float32
    numpy.testing.assert_allclose(
        flat_calibrated_pixels,
        expected_calibrated_pixels,
        rtol=1e-6,
        atol=1e-6,
        equal_nan=True,
    )
    assert flat_calibrated_pixels[0, 0, 0] < 0.0


def test_master_flat_without_finite_positive_pixels_raises():
    """Reject a master flat that contains no finite positive pixels."""
    master_flat_pixels = numpy.array(
        [[0.0, -1.0], [numpy.nan, numpy.inf]], dtype=numpy.float32
    )
    with pytest.raises(ValueError, match="finite positive pixel"):
        apply_image_calibration(
            numpy.ones((2, 2), dtype=numpy.float32),
            master_flat_pixels=master_flat_pixels,
        )


def test_flat_calibration_subtracts_bias_or_dark_flat_without_rescaling():
    """Subtract bias or dark-flat masters directly in flat calibration mode."""
    source_image_pixels = numpy.array(
        [[-10.0, 20.0], [30.0, 50.0]], dtype=numpy.float32
    )
    master_bias_pixels = numpy.full(
        (2, 2), 2.0, dtype=numpy.float32
    )
    master_dark_flat_pixels = numpy.array(
        [[1.0, 2.0], [3.0, 4.0]], dtype=numpy.float32
    )

    bias_calibrated_pixels = apply_image_calibration(
        source_image_pixels,
        calibration_processing_mode="flat",
        master_bias_pixels=master_bias_pixels,
    )
    numpy.testing.assert_array_equal(
        bias_calibrated_pixels,
        source_image_pixels - master_bias_pixels,
    )

    dark_flat_calibrated_pixels = apply_image_calibration(
        source_image_pixels,
        calibration_processing_mode="flat",
        master_dark_flat_pixels=master_dark_flat_pixels,
    )
    numpy.testing.assert_array_equal(
        dark_flat_calibrated_pixels,
        source_image_pixels - master_dark_flat_pixels,
    )


@pytest.mark.parametrize(
    ("calibration_keyword_values", "expected_error_message"),
    [
        (
            {"calibration_processing_mode": "light"},
            "requires at least one calibration master",
        ),
        (
            {
                "calibration_processing_mode": "light",
                "master_dark_flat_pixels": True,
            },
            "does not accept master_dark_flat",
        ),
        (
            {"calibration_processing_mode": "flat"},
            "requires master_bias or master_dark_flat",
        ),
        (
            {
                "calibration_processing_mode": "flat",
                "master_dark_pixels": True,
            },
            "does not accept master_dark",
        ),
        (
            {
                "calibration_processing_mode": "flat",
                "master_flat_pixels": True,
            },
            "does not accept master_flat",
        ),
        (
            {
                "calibration_processing_mode": "flat",
                "master_bias_pixels": True,
                "master_dark_flat_pixels": True,
            },
            "either master_bias or master_dark_flat",
        ),
    ],
)
def test_rejects_invalid_mode_connections(
    calibration_keyword_values, expected_error_message
):
    """Reject invalid calibration master combinations for the selected mode.

    Args:
        calibration_keyword_values: Keyword values describing connected master inputs.
        expected_error_message: Validation diagnostic expected from the calibration function.
    """
    source_image_pixels = numpy.ones((2, 2), dtype=numpy.float32)
    calibration_keyword_values_by_name = {
        calibration_keyword_name: (
            source_image_pixels
            if isinstance(supplied_keyword_value, bool)
            else supplied_keyword_value
        )
        for (
            calibration_keyword_name,
            supplied_keyword_value,
        ) in calibration_keyword_values.items()
    }
    with pytest.raises(ValueError, match=expected_error_message):
        apply_image_calibration(
            source_image_pixels,
            **calibration_keyword_values_by_name,
        )


def test_rejects_unknown_mode_and_mismatched_shapes():
    """Reject unknown calibration modes and mismatched master shapes."""
    source_image_pixels = numpy.ones((2, 2), dtype=numpy.float32)
    with pytest.raises(ValueError, match="Unknown Image Calibration type"):
        apply_image_calibration(
            source_image_pixels,
            calibration_processing_mode="bias",
            master_bias_pixels=source_image_pixels,
        )
    with pytest.raises(ValueError, match="master_flat shape"):
        apply_image_calibration(
            source_image_pixels,
            master_flat_pixels=numpy.ones((3, 3), dtype=numpy.float32),
        )
    with pytest.raises(ValueError, match="master_bias shape"):
        apply_image_calibration(
            source_image_pixels,
            calibration_processing_mode="flat",
            master_bias_pixels=numpy.ones((2, 3), dtype=numpy.float32),
        )


def test_execute_preserves_bayer_mosaic_and_header(tmp_path):
    """Execute flat calibration while preserving the Bayer mosaic and metadata."""
    source_image_pixels = numpy.array(
        [[10.0, 20.0], [30.0, 40.0]], dtype=numpy.float32
    )
    master_bias_pixels = numpy.array(
        [[1.0, 2.0], [3.0, 4.0]], dtype=numpy.float32
    )
    source_image_path = tmp_path / "cfa.fits"
    master_bias_path = tmp_path / "bias.fits"
    calibrated_output_path = tmp_path / "result.fits"
    fits.writeto(
        source_image_path,
        source_image_pixels,
        fits.Header({"BAYERPAT": "RGGB", "EXPTIME": 120}),
    )
    fits.writeto(master_bias_path, master_bias_pixels)
    node_execution_context = NodeExecutionContext(
        {
            image_calibration.SOURCE_IMAGE_INPUT: source_image_path,
            image_calibration.MASTER_BIAS_INPUT: master_bias_path,
            image_calibration.MASTER_DARK_INPUT: None,
            image_calibration.MASTER_FLAT_INPUT: None,
            image_calibration.MASTER_DARK_FLAT_INPUT: None,
            image_calibration.CALIBRATION_TYPE_PARAMETER: "flat",
            image_calibration.DARK_CONTAINS_BIAS_PARAMETER: True,
        },
        {
            image_calibration.CALIBRATED_IMAGE_OUTPUT: (
                calibrated_output_path,
            )
        },
        BasicNodesEnvironment(),
        lambda: None,
        input_sizes_by_port={
            image_calibration.SOURCE_IMAGE_INPUT: (2, 2),
            image_calibration.MASTER_BIAS_INPUT: (2, 2),
        },
    )

    node_execution_context.input_sizes_by_port[
        image_calibration.MASTER_BIAS_INPUT
    ] = (3, 2)
    with pytest.raises(ValueError, match="dimensions"):
        image_calibration.run_image_calibration_node(
            node_execution_context
        )
    node_execution_context.input_sizes_by_port[
        image_calibration.MASTER_BIAS_INPUT
    ] = (2, 2)
    image_calibration.run_image_calibration_node(node_execution_context)

    calibrated_result_pixels, calibrated_header_values = fits.getdata(
        calibrated_output_path, header=True
    )
    numpy.testing.assert_array_equal(
        calibrated_result_pixels,
        source_image_pixels - master_bias_pixels,
    )
    assert calibrated_header_values["BAYERPAT"] == "RGGB"
    assert calibrated_header_values["EXPTIME"] == 120
    assert calibrated_header_values["BITPIX"] == -32
