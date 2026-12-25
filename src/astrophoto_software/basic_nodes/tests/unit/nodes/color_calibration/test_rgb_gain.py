"""Check independent RGB gain multiplication and node defaults."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import NodeExecutionContext
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.color_calibration import rgb_gain


def _create_rgb_gain_context(
    temporary_directory_path,
    source_image_pixels,
    *,
    has_bayer_pattern=False,
):
    """Build a node context with representative non-unity RGB gain values.

    Args:
        temporary_directory_path: Pytest temporary directory receiving generated FITS files.
        source_image_pixels: Float32 RGB image samples written to the input FITS file.
        has_bayer_pattern: Whether to mark the FITS input as an undebayered mosaic.

    Returns:
        Node context configured with non-unity red, green, and blue gain factors.
    """
    source_fits_path = temporary_directory_path / "input.fits"
    fits_header_values = fits.Header(
        {"ROWORDER": "TOP-DOWN", "EXPTIME": 45}
    )
    if has_bayer_pattern:
        fits_header_values["BAYERPAT"] = "RGGB"
    fits.writeto(
        source_fits_path,
        source_image_pixels,
        fits_header_values,
        overwrite=True,
    )
    return NodeExecutionContext(
        {
            rgb_gain.SOURCE_IMAGE_INPUT: source_fits_path,
            rgb_gain.RED_GAIN_FACTOR_PARAMETER: 0.5,
            rgb_gain.GREEN_GAIN_FACTOR_PARAMETER: 2.0,
            rgb_gain.BLUE_GAIN_FACTOR_PARAMETER: 3.0,
        },
        {
            rgb_gain.RGB_GAIN_ADJUSTED_IMAGE_OUTPUT: (
                temporary_directory_path / "output.fits",
            )
        },
        BasicNodesEnvironment(),
        lambda: None,
    )


def test_rgb_gain_multiplies_each_plane_without_clipping(tmp_path):
    """Multiply each RGB plane by its gain without clipping signed or high values."""
    source_image_pixels = numpy.array(
        [
            [[-2.0, 3.0], [0.25, numpy.nan]],
            [[1.5, -4.0], [0.5, 2.0]],
            [[10.0, 0.1], [-3.0, 4.0]],
        ],
        dtype=numpy.float32,
    )
    node_execution_context = _create_rgb_gain_context(
        tmp_path, source_image_pixels
    )
    rgb_gain.run_rgb_gain_node(node_execution_context)

    gained_result_pixels, result_header_values = fits.getdata(
        node_execution_context.get_output_path(
            rgb_gain.RGB_GAIN_ADJUSTED_IMAGE_OUTPUT
        ),
        header=True,
    )
    expected_gained_pixels = source_image_pixels * numpy.asarray(
        [0.5, 2.0, 3.0], dtype=numpy.float32
    )[:, None, None]
    numpy.testing.assert_allclose(
        gained_result_pixels,
        expected_gained_pixels,
        atol=1e-6,
        equal_nan=True,
    )
    assert gained_result_pixels[0, 0, 0] < 0
    assert gained_result_pixels[2, 0, 0] > 1
    assert numpy.isnan(gained_result_pixels[0, 1, 1])
    assert result_header_values["BITPIX"] == -32
    assert result_header_values["EXPTIME"] == 45


def test_rgb_gain_defaults_are_unity_and_reject_non_rgb_or_bayer(tmp_path):
    """Use unity gain defaults and reject monochrome or Bayer inputs."""
    gain_parameter_definitions = (
        rgb_gain.RED_GAIN_FACTOR_PARAMETER,
        rgb_gain.GREEN_GAIN_FACTOR_PARAMETER,
        rgb_gain.BLUE_GAIN_FACTOR_PARAMETER,
    )
    assert [
        gain_parameter_definition.default_parameter_value
        for gain_parameter_definition in gain_parameter_definitions
    ] == [1.0, 1.0, 1.0]
    source_image_pixels = numpy.ones((3, 4, 4), dtype=numpy.float32)
    numpy.testing.assert_array_equal(
        rgb_gain.apply_rgb_channel_gains(source_image_pixels),
        source_image_pixels,
    )
    with pytest.raises(ValueError, match="RGB image"):
        rgb_gain.apply_rgb_channel_gains(
            numpy.ones((4, 4), dtype=numpy.float32)
        )
    with pytest.raises(ValueError, match="Debayer"):
        rgb_gain.run_rgb_gain_node(
            _create_rgb_gain_context(
                tmp_path, source_image_pixels, has_bayer_pattern=True
            )
        )


def test_rgb_gain_node_declaration():
    """Declare RGB gain parameters, one result port, and non-batch execution."""
    rgb_gain_node_definition = rgb_gain.RGB_GAIN_NODE_DEFINITION
    assert rgb_gain_node_definition.node_type_identifier == "AstroPhotoRGBGain"
    assert (
        rgb_gain_node_definition.category_label_text.english_text_value
        == "Color Calibration"
    )
    assert rgb_gain_node_definition.category_label_text.chinese_text_value == "色彩校正"
    assert [
        node_parameter_definition.declared_parameter_identifier
        for node_parameter_definition in rgb_gain_node_definition.declared_parameter_descriptors
    ] == ["red_gain", "green_gain", "blue_gain"]
    assert [
        output_port_definition.node_port_identifier
        for output_port_definition in rgb_gain_node_definition.declared_output_ports
    ] == ["result"]
    assert rgb_gain_node_definition.batch_execution_policy is not None
    assert (
        not rgb_gain_node_definition.batch_execution_policy.has_size_matching_requirement
    )
