"""Check RGB sky neutralization against hand-calculated channel medians."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import (
    NodeExecutionContext,
    NodePreviewComponent,
    RectangleSelectorControl,
)
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.background import (
    background_neutralization,
)


def _create_node_context(
    temporary_directory_path,
    source_image_pixels,
    sky_region_rectangle,
    *,
    has_bayer_pattern=False,
):
    """Build a node context with a synthetic FITS input and output destination.

    Args:
        temporary_directory_path: Pytest temporary directory receiving generated files.
        source_image_pixels: Float32 source image samples written to the input FITS file.
        sky_region_rectangle: Sky selection in display pixel coordinates, or None.
        has_bayer_pattern: Whether to write a Bayer pattern marker to the FITS header.

    Returns:
        Node context configured with the source input and generated output path.
    """
    source_fits_path = temporary_directory_path / "input.fits"
    fits_header_values = fits.Header(
        {"ROWORDER": "TOP-DOWN", "EXPTIME": 30}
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
            background_neutralization.SOURCE_IMAGE_INPUT: source_fits_path,
            background_neutralization.SKY_REGION_PARAMETER: sky_region_rectangle,
        },
        {
            background_neutralization.NEUTRALIZED_IMAGE_OUTPUT: (
                temporary_directory_path / "output.fits",
            )
        },
        BasicNodesEnvironment(),
        lambda: None,
    )


def test_background_neutralization_moves_channel_medians_to_the_middle_value(
    tmp_path,
):
    """Shift each RGB channel median to the middle of channel medians."""
    source_image_pixels = numpy.empty((3, 5, 6), dtype=numpy.float32)
    source_image_pixels[0] = -2.0
    source_image_pixels[1] = 3.0
    source_image_pixels[2] = 0.1
    source_image_pixels[0, 0, 0] = numpy.nan
    source_image_pixels[0, 1:3, 1:4] = [
        [0.1, 0.2, 0.3],
        [0.4, 0.5, numpy.nan],
    ]
    source_image_pixels[1, 1:3, 1:4] = [
        [0.2, 0.4, 0.6],
        [0.8, numpy.nan, 1.2],
    ]
    source_image_pixels[2, 1:3, 1:4] = [
        [1.0, 1.5, numpy.nan],
        [2.5, 3.0, 3.5],
    ]
    node_execution_context = _create_node_context(
        tmp_path, source_image_pixels, (1, 1, 3, 2)
    )
    background_neutralization.run_background_neutralization_node(
        node_execution_context
    )

    neutralized_image_pixels, result_header_values = fits.getdata(
        node_execution_context.get_output_path(
            background_neutralization.NEUTRALIZED_IMAGE_OUTPUT
        ),
        header=True,
    )
    channel_median_offsets = numpy.asarray(
        [0.3, 0.0, -1.9], dtype=numpy.float32
    )
    expected_neutralized_pixels = (
        source_image_pixels + channel_median_offsets[:, None, None]
    )
    numpy.testing.assert_allclose(
        neutralized_image_pixels,
        expected_neutralized_pixels,
        atol=1e-5,
        equal_nan=True,
    )
    reference_region_pixels = neutralized_image_pixels[:, 1:3, 1:4]
    numpy.testing.assert_allclose(
        [
            numpy.nanmedian(reference_channel_plane)
            for reference_channel_plane in reference_region_pixels
        ],
        [0.6, 0.6, 0.6],
        atol=1e-5,
    )
    assert numpy.nanmin(neutralized_image_pixels) < 0
    assert numpy.nanmax(neutralized_image_pixels) > 1
    assert numpy.isnan(neutralized_image_pixels[0, 0, 0])
    assert result_header_values["BITPIX"] == -32
    assert result_header_values["EXPTIME"] == 30


def test_background_neutralization_requires_sky_region_and_debayered_rgb(
    tmp_path,
):
    """Reject missing sky selections, non-RGB inputs, and Bayer mosaics."""
    source_image_pixels = numpy.ones((3, 4, 5), dtype=numpy.float32)
    with pytest.raises(ValueError, match="sky region"):
        background_neutralization.run_background_neutralization_node(
            _create_node_context(tmp_path, source_image_pixels, None)
        )
    with pytest.raises(ValueError, match="RGB image"):
        background_neutralization.normalize_rgb_background_levels(
            numpy.ones((5, 6), dtype=numpy.float32), (1, 1, 2, 2)
        )
    with pytest.raises(ValueError, match="Debayer"):
        background_neutralization.run_background_neutralization_node(
            _create_node_context(
                tmp_path,
                source_image_pixels,
                (1, 1, 2, 2),
                has_bayer_pattern=True,
            )
        )


def test_background_neutralization_node_declaration():
    """Declare sky-region background neutralization with a linked preview selector."""
    neutralization_node_definition = (
        background_neutralization.BACKGROUND_NEUTRALIZATION_NODE_DEFINITION
    )
    assert (
        neutralization_node_definition.node_type_identifier
        == "AstroPhotoBackgroundNeutralizationV2"
    )
    assert (
        neutralization_node_definition.category_label_text.english_text_value
        == "Background"
    )
    assert (
        neutralization_node_definition.category_label_text.chinese_text_value
        == "背景"
    )
    assert [
        node_parameter_definition.declared_parameter_identifier
        for node_parameter_definition in neutralization_node_definition.declared_parameter_descriptors
    ] == ["sky_region"]
    assert [
        output_port_definition.node_port_identifier
        for output_port_definition in neutralization_node_definition.declared_output_ports
    ] == ["result"]
    assert any(
        isinstance(node_component_definition, RectangleSelectorControl)
        for node_component_definition in neutralization_node_definition.declared_component_descriptors
    )
    node_preview_component = next(
        node_component_definition
        for node_component_definition in neutralization_node_definition.declared_component_descriptors
        if isinstance(node_component_definition, NodePreviewComponent)
    )
    assert (
        node_preview_component.default_preview_port
        is background_neutralization.SOURCE_IMAGE_INPUT
    )
    assert set(node_preview_component.preview_source_ports) == {
        background_neutralization.SOURCE_IMAGE_INPUT,
        background_neutralization.NEUTRALIZED_IMAGE_OUTPUT,
    }
    assert neutralization_node_definition.batch_execution_policy is not None
    assert (
        neutralization_node_definition.batch_execution_policy.has_size_matching_requirement
    )
