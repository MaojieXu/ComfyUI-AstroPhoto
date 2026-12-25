"""Check white balance against hand-calculated robust reference medians."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import (
    NodeExecutionContext,
    NodePreviewComponent,
    RectangleSelectorControl,
)
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.color_calibration import white_balance


def _create_white_balance_context(
    temporary_directory_path,
    source_image_pixels,
    neutral_reference_rectangle,
    *,
    has_bayer_pattern=False,
):
    """Build a node context with a synthetic FITS input and neutral reference.

    Args:
        temporary_directory_path: Pytest temporary directory receiving generated FITS files.
        source_image_pixels: Float32 RGB image samples written to the input FITS file.
        neutral_reference_rectangle: Display rectangle as left, top, width, and height.
        has_bayer_pattern: Whether to mark the FITS input as an undebayered mosaic.

    Returns:
        Node context configured for white-balance execution.
    """
    source_fits_path = temporary_directory_path / "input.fits"
    fits_header_values = fits.Header(
        {"ROWORDER": "TOP-DOWN", "EXPTIME": 75}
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
            white_balance.SOURCE_IMAGE_INPUT: source_fits_path,
            white_balance.NEUTRAL_REFERENCE_REGION_PARAMETER: neutral_reference_rectangle,
        },
        {
            white_balance.WHITE_BALANCED_IMAGE_OUTPUT: (
                temporary_directory_path / "output.fits",
            )
        },
        BasicNodesEnvironment(),
        lambda: None,
    )


def test_white_balance_uses_all_finite_reference_pixels(tmp_path):
    """Scale channels from all finite pixels in the neutral reference region."""
    source_image_pixels = numpy.empty((3, 4, 5), dtype=numpy.float32)
    source_image_pixels[0] = -0.5
    source_image_pixels[1] = 2.0
    source_image_pixels[2] = 1.5
    source_image_pixels[0, 1:3, 1:4] = [
        [-0.2, -0.1, 0.1],
        [0.2, 0.3, numpy.nan],
    ]
    source_image_pixels[1, 1:3, 1:4] = [
        [-0.1, 0.0, 0.2],
        [0.3, 0.4, numpy.nan],
    ]
    source_image_pixels[2, 1:3, 1:4] = [
        [-0.1, -0.05, 0.05],
        [0.1, 0.15, numpy.nan],
    ]
    node_execution_context = _create_white_balance_context(
        tmp_path, source_image_pixels, (1, 1, 3, 2)
    )
    white_balance.run_white_balance_node(node_execution_context)

    balanced_result_pixels, result_header_values = fits.getdata(
        node_execution_context.get_output_path(
            white_balance.WHITE_BALANCED_IMAGE_OUTPUT
        ),
        header=True,
    )
    expected_balanced_pixels = source_image_pixels * numpy.asarray(
        [2.0, 1.0, 4.0], dtype=numpy.float32
    )[:, None, None]
    numpy.testing.assert_allclose(
        balanced_result_pixels,
        expected_balanced_pixels,
        atol=1e-6,
        equal_nan=True,
    )
    assert result_header_values["BITPIX"] == -32
    assert result_header_values["EXPTIME"] == 75
    reference_region_pixels = balanced_result_pixels[:, 1:3, 1:4]
    numpy.testing.assert_allclose(
        [
            numpy.nanmedian(reference_channel_plane)
            for reference_channel_plane in reference_region_pixels
        ],
        [0.2, 0.2, 0.2],
        atol=1e-6,
    )


def test_white_balance_requires_positive_reference_and_debayered_input(tmp_path):
    """Reject missing references, zero medians, and undebayered RGB mosaics."""
    source_image_pixels = numpy.ones((3, 4, 5), dtype=numpy.float32)
    with pytest.raises(ValueError, match="neutral reference"):
        white_balance.run_white_balance_node(
            _create_white_balance_context(tmp_path, source_image_pixels, None)
        )
    with pytest.raises(ValueError, match="Debayer"):
        white_balance.run_white_balance_node(
            _create_white_balance_context(
                tmp_path,
                source_image_pixels,
                (1, 1, 2, 2),
                has_bayer_pattern=True,
            )
        )
    mixed_reference_pixels = source_image_pixels.copy()
    mixed_reference_pixels[0, 1:3, 1:4] = [
        [-3.0, -2.0, -1.0],
        [0.0, 0.1, 0.2],
    ]
    with pytest.raises(ValueError, match="positive robust medians"):
        white_balance.normalize_rgb_channel_levels(
            mixed_reference_pixels, (1, 1, 3, 2)
        )
    zero_reference_pixels = source_image_pixels.copy()
    zero_reference_pixels[:, 1:3, 1:3] = 0.0
    with pytest.raises(ValueError, match="positive robust medians"):
        white_balance.normalize_rgb_channel_levels(
            zero_reference_pixels, (1, 1, 2, 2)
        )


def test_white_balance_node_declaration():
    """Declare neutral-reference selection, linked preview, and batch execution."""
    white_balance_node_definition = (
        white_balance.WHITE_BALANCE_NODE_DEFINITION
    )
    assert (
        white_balance_node_definition.node_type_identifier == "AstroPhotoWhiteBalance"
    )
    assert (
        white_balance_node_definition.category_label_text.english_text_value
        == "Color Calibration"
    )
    assert (
        white_balance_node_definition.category_label_text.chinese_text_value
        == "色彩校正"
    )
    assert [
        node_parameter_definition.declared_parameter_identifier
        for node_parameter_definition in white_balance_node_definition.declared_parameter_descriptors
    ] == ["neutral_reference"]
    assert [
        output_port_definition.node_port_identifier
        for output_port_definition in white_balance_node_definition.declared_output_ports
    ] == ["result"]
    assert any(
        isinstance(node_component_definition, RectangleSelectorControl)
        for node_component_definition in white_balance_node_definition.declared_component_descriptors
    )
    node_preview_component = next(
        node_component_definition
        for node_component_definition in white_balance_node_definition.declared_component_descriptors
        if isinstance(node_component_definition, NodePreviewComponent)
    )
    assert (
        node_preview_component.default_preview_port
        is white_balance.SOURCE_IMAGE_INPUT
    )
    assert set(node_preview_component.preview_source_ports) == {
        white_balance.SOURCE_IMAGE_INPUT,
        white_balance.WHITE_BALANCED_IMAGE_OUTPUT,
    }
    assert white_balance_node_definition.batch_execution_policy is not None
    assert (
        white_balance_node_definition.batch_execution_policy.has_size_matching_requirement
    )
