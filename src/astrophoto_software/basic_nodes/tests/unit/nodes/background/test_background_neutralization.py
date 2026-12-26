"""Check RGB sky neutralization against hand-calculated channel medians."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import NodePreviewComponent, RectangleSelectorControl
from astrophoto_software.basic_nodes.nodes.background import background_neutralization


def test_background_neutralization_moves_channel_medians_to_the_middle_value(create_image_node_context):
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
    node_execution_context = create_image_node_context(
        background_neutralization.BACKGROUND_NEUTRALIZATION_NODE_DEFINITION,
        source_image_pixels,
        {background_neutralization.SKY_REGION_PARAMETER: (1, 1, 3, 2)},
        exposure_time_seconds=30,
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


def test_background_neutralization_requires_sky_region_and_debayered_rgb(create_image_node_context):
    """Reject missing sky selections, non-RGB inputs, and Bayer mosaics."""
    source_image_pixels = numpy.ones((3, 4, 5), dtype=numpy.float32)
    with pytest.raises(ValueError, match="sky region"):
        background_neutralization.run_background_neutralization_node(
            create_image_node_context(
                background_neutralization.BACKGROUND_NEUTRALIZATION_NODE_DEFINITION,
                source_image_pixels,
                {background_neutralization.SKY_REGION_PARAMETER: None},
                exposure_time_seconds=30,
            )
        )
    with pytest.raises(ValueError, match="RGB image"):
        background_neutralization.normalize_rgb_background_levels(
            numpy.ones((5, 6), dtype=numpy.float32), (1, 1, 2, 2)
        )
    with pytest.raises(ValueError, match="Debayer"):
        background_neutralization.run_background_neutralization_node(
            create_image_node_context(
                background_neutralization.BACKGROUND_NEUTRALIZATION_NODE_DEFINITION,
                source_image_pixels,
                {background_neutralization.SKY_REGION_PARAMETER: (1, 1, 2, 2)},
                exposure_time_seconds=30,
                stored_bayer_pattern="RGGB",
            )
        )


@pytest.mark.parametrize("invalid_sky_rectangle", [(-1, 0, 1, 2), (1, -1, 1, 1), (0, 0, 0, 1), (4, 0, 2, 2), (0, 3, 1, 2)])
def test_neutralization_rejects_invalid_storage_rectangle(invalid_sky_rectangle):
    """Reject an invalid sky region before taking medians."""
    with pytest.raises(ValueError, match="Background Neutralization sky region .* is outside the image"):
        background_neutralization.normalize_rgb_background_levels(numpy.ones((3, 4, 5), dtype=numpy.float32), invalid_sky_rectangle)


def test_neutralization_samples_bottom_up_rows_and_accepts_negative_medians(create_image_node_context):
    """Map the top display row to the last stored row before measuring its sky."""
    source_image_pixels = numpy.zeros((3, 4, 5), dtype=numpy.float32)
    source_image_pixels[:, -1, :] = numpy.array([-2.0, 0.0, 3.0])[:, None]
    node_execution_context = create_image_node_context(
        background_neutralization.BACKGROUND_NEUTRALIZATION_NODE_DEFINITION,
        source_image_pixels,
        {background_neutralization.SKY_REGION_PARAMETER: (0, 0, 5, 1)},
        exposure_time_seconds=30,
        row_order_name="BOTTOM-UP",
    )
    background_neutralization.run_background_neutralization_node(node_execution_context)
    result_image_pixels = fits.getdata(node_execution_context.get_output_path(background_neutralization.NEUTRALIZED_IMAGE_OUTPUT))
    numpy.testing.assert_array_equal(result_image_pixels[:, -1, :], 0.0)
    numpy.testing.assert_array_equal(result_image_pixels[:, 0, 0], [2.0, 0.0, -3.0])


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
