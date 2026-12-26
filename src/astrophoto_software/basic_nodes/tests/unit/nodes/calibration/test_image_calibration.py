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

    dark_only_corrected_pixels = apply_image_calibration(
        source_image_pixels, master_dark_pixels=master_dark_pixels
    )
    numpy.testing.assert_array_equal(
        dark_only_corrected_pixels,
        source_image_pixels - master_dark_pixels,
    )
    with pytest.raises(ValueError, match="rejects master_bias with master_dark"):
        apply_image_calibration(
            source_image_pixels,
            master_bias_pixels=master_bias_pixels,
            master_dark_pixels=master_dark_pixels,
            is_bias_in_master_dark=True,
        )

    dark_and_bias_corrected_pixels = apply_image_calibration(
        source_image_pixels,
        master_bias_pixels=master_bias_pixels,
        master_dark_pixels=master_dark_pixels,
        is_bias_in_master_dark=False,
    )
    numpy.testing.assert_array_equal(
        dark_and_bias_corrected_pixels,
        source_image_pixels - master_dark_pixels - master_bias_pixels,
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


def test_flat_correction_masks_overflow_without_modifying_input():
    """Reject an infinite normalized response as well as an overflowing quotient."""
    maximum_sample_value = numpy.finfo(numpy.float32).max
    source_image_pixels = numpy.array([[maximum_sample_value, 6.0, 9.0, -2.0], [1.0, 1.0, 1.0, 1.0]], dtype=numpy.float32)
    master_flat_pixels = numpy.array([[0.25, 0.5, maximum_sample_value, 0.5], [0.0, -1.0, numpy.inf, numpy.nan]], dtype=numpy.float32)
    source_image_pixels.flags.writeable = False
    master_flat_pixels.flags.writeable = False
    calibrated_image_pixels = apply_image_calibration(source_image_pixels, master_flat_pixels=master_flat_pixels)
    numpy.testing.assert_array_equal(
        calibrated_image_pixels,
        [[numpy.nan, 6.0, numpy.nan, -2.0], [numpy.nan, numpy.nan, numpy.nan, numpy.nan]],
    )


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
    ("calibration_processing_mode", "connected_master_names", "expected_error_message"),
    [
        ("light", (), "requires at least one calibration master"),
        ("light", ("master_dark_flat_pixels",), "does not accept master_dark_flat"),
        ("flat", (), "requires master_bias or master_dark_flat"),
        ("flat", ("master_dark_pixels",), "does not accept master_dark"),
        ("flat", ("master_flat_pixels",), "does not accept master_flat"),
        ("flat", ("master_flat_pixels", "master_dark_pixels"), "does not accept master_dark, master_flat"),
        ("flat", ("master_bias_pixels", "master_dark_flat_pixels"), "either master_bias or master_dark_flat"),
    ],
)
def test_calibration_rejects_invalid_master_connections(calibration_processing_mode, connected_master_names, expected_error_message):
    """Reject invalid calibration master combinations for the selected mode.

    Args:
        calibration_processing_mode: Light or flat frame mode.
        connected_master_names: Master parameters supplied with actual arrays.
        expected_error_message: Validation diagnostic expected from the calibration function.
    """
    source_image_pixels = numpy.ones((2, 2), dtype=numpy.float32)
    with pytest.raises(ValueError, match=expected_error_message):
        apply_image_calibration(
            source_image_pixels,
            calibration_processing_mode=calibration_processing_mode,
            **dict.fromkeys(connected_master_names, source_image_pixels),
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
    with pytest.raises(ValueError, match="master_dark shape"):
        apply_image_calibration(source_image_pixels, master_dark_pixels=numpy.ones((3, 2, 2), dtype=numpy.float32))


@pytest.mark.parametrize(
    ("calibration_processing_mode", "connected_master_values", "expected_calibrated_pixels"),
    [
        ("light", {"master_bias": 1, "master_dark": 2, "master_flat": [[0.5, 1], [1, 2]]}, [[14, 7], [7, 3.5]]),
        ("flat", {"master_dark_flat": 4}, [[6, 6], [6, 6]]),
    ],
)
def test_calibration_loads_connected_masters_by_port(
    tmp_path, calibration_processing_mode, connected_master_values, expected_calibrated_pixels
):
    """Load each connected file for its own role and skip disconnected inputs."""
    input_image_paths = {}
    for input_image_port in image_calibration.IMAGE_CALIBRATION_NODE_DEFINITION.declared_input_ports:
        input_port_name = input_image_port.node_port_identifier
        fixture_pixel_values = 10 if input_port_name == "image" else connected_master_values.get(input_port_name)
        if fixture_pixel_values is None:
            input_image_paths[input_image_port] = None
            continue
        input_image_path = tmp_path / f"{input_port_name}.fits"
        fits.writeto(input_image_path, numpy.full((2, 2), fixture_pixel_values, dtype=numpy.float32))
        input_image_paths[input_image_port] = input_image_path
    calibrated_output_path = tmp_path / "result.fits"
    node_execution_context = NodeExecutionContext(
        {
            **input_image_paths,
            image_calibration.CALIBRATION_TYPE_PARAMETER: calibration_processing_mode,
            image_calibration.DARK_CONTAINS_BIAS_PARAMETER: False,
        },
        {image_calibration.CALIBRATED_IMAGE_OUTPUT: (calibrated_output_path,)},
        BasicNodesEnvironment(),
        lambda: None,
        input_sizes_by_port={
            input_image_port: (2, 2) for input_image_port, input_image_path in input_image_paths.items() if input_image_path is not None
        },
    )
    image_calibration.run_image_calibration_node(node_execution_context)
    numpy.testing.assert_array_equal(fits.getdata(calibrated_output_path), expected_calibrated_pixels)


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
    fits.writeto(master_bias_path, numpy.ones((3, 2, 2), dtype=numpy.float32), overwrite=True)
    with pytest.raises(ValueError, match="master_bias shape"):
        image_calibration.run_image_calibration_node(node_execution_context)
    assert not calibrated_output_path.exists()
    fits.writeto(master_bias_path, master_bias_pixels, overwrite=True)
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
