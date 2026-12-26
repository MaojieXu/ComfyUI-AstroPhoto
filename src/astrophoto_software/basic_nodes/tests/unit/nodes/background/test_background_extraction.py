"""Check per-plane photutils background extraction and mesh dimensions."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import (
    NodePreviewComponent,
    SliderControlComponent,
)
from astrophoto_software.basic_nodes.nodes.background import (
    background_extraction,
)


def test_background_extraction_removes_each_plane_model_and_preserves_nan(create_image_node_context):
    """Subtract each estimated plane model while preserving NaN samples."""
    plane_background_levels = numpy.asarray(
        [-0.25, 0.75, 2.0], dtype=numpy.float32
    )
    source_image_pixels = numpy.broadcast_to(
        plane_background_levels[:, None, None], (3, 16, 16)
    ).copy()
    source_image_pixels[:, 8, 8] += 5.0
    source_image_pixels[:, 0, 0] = numpy.nan
    node_execution_context = create_image_node_context(
        background_extraction.BACKGROUND_EXTRACTION_NODE_DEFINITION,
        source_image_pixels,
        {background_extraction.BACKGROUND_BOX_SIZE_PIXEL_PARAMETER: 8},
        exposure_time_seconds=60,
    )
    background_extraction.run_background_extraction_node(node_execution_context)

    (
        background_subtracted_pixels,
        result_header_values,
    ) = fits.getdata(
        node_execution_context.get_output_path(
            background_extraction.BACKGROUND_SUBTRACTED_IMAGE_OUTPUT
        ),
        header=True,
    )
    estimated_background_pixels, model_header_values = fits.getdata(
        node_execution_context.get_output_path(
            background_extraction.ESTIMATED_BACKGROUND_IMAGE_OUTPUT
        ),
        header=True,
    )
    expected_background_image = numpy.broadcast_to(
        plane_background_levels[:, None, None],
        estimated_background_pixels.shape,
    )
    numpy.testing.assert_allclose(
        estimated_background_pixels, expected_background_image, atol=1e-5
    )
    expected_subtracted_pixels = numpy.zeros_like(source_image_pixels)
    expected_subtracted_pixels[:, 8, 8] = 5.0
    expected_subtracted_pixels[:, 0, 0] = numpy.nan
    numpy.testing.assert_allclose(
        background_subtracted_pixels,
        expected_subtracted_pixels,
        atol=1e-5,
        equal_nan=True,
    )
    assert numpy.isnan(background_subtracted_pixels[:, 0, 0]).all()
    assert result_header_values["BITPIX"] == -32
    assert model_header_values["BITPIX"] == -32
    assert result_header_values["EXPTIME"] == model_header_values["EXPTIME"] == 60


def test_box_size_changes_background_without_modifying_input(create_image_node_context):
    """Use the requested mesh size without modifying source image pixels."""
    (
        pixel_row_indices,
        pixel_column_indices,
    ) = numpy.mgrid[0:16, 0:16]
    source_image_pixels = (
        0.5
        + 0.03 * pixel_column_indices
        - 0.02 * pixel_row_indices
        + 0.002 * (pixel_column_indices - 7) ** 2
    ).astype(numpy.float32)
    original_image_pixels = source_image_pixels.copy()
    node_execution_context = create_image_node_context(
        background_extraction.BACKGROUND_EXTRACTION_NODE_DEFINITION,
        source_image_pixels,
        {background_extraction.BACKGROUND_BOX_SIZE_PIXEL_PARAMETER: 16},
        exposure_time_seconds=60,
    )
    background_extraction.run_background_extraction_node(node_execution_context)

    estimated_background_image = fits.getdata(
        node_execution_context.get_output_path(
            background_extraction.ESTIMATED_BACKGROUND_IMAGE_OUTPUT
        )
    )
    _, finer_mesh_background = background_extraction.compute_background_subtraction(source_image_pixels, maximum_box_size_pixels=8)
    _, expected_background_image = background_extraction.compute_background_subtraction(source_image_pixels, maximum_box_size_pixels=16)
    numpy.testing.assert_allclose(
        estimated_background_image, expected_background_image, atol=1e-6
    )
    assert not numpy.allclose(estimated_background_image, finer_mesh_background)
    numpy.testing.assert_array_equal(source_image_pixels, original_image_pixels)
    numpy.testing.assert_array_equal(fits.getdata(node_execution_context[background_extraction.SOURCE_IMAGE_INPUT]), original_image_pixels)


def test_background_extraction_rejects_bayer_and_invalid_inputs(create_image_node_context):
    """Reject Bayer mosaics, non-RGB shapes, and non-positive box sizes."""
    source_image_pixels = numpy.ones((8, 8), dtype=numpy.float32)
    with pytest.raises(ValueError, match="Debayer"):
        background_extraction.run_background_extraction_node(
            create_image_node_context(
                background_extraction.BACKGROUND_EXTRACTION_NODE_DEFINITION,
                source_image_pixels,
                {background_extraction.BACKGROUND_BOX_SIZE_PIXEL_PARAMETER: 8},
                exposure_time_seconds=60,
                stored_bayer_pattern="RGGB",
            )
        )
    with pytest.raises(ValueError, match="grayscale or RGB"):
        background_extraction.compute_background_subtraction(
            numpy.ones((2, 8, 8), dtype=numpy.float32)
        )
    with pytest.raises(ValueError, match="positive"):
        background_extraction.compute_background_subtraction(
            source_image_pixels, maximum_box_size_pixels=0
        )


def test_background_extraction_node_declaration():
    """Declare box-sized background extraction with preview and output bounds."""
    extraction_node_definition = (
        background_extraction.BACKGROUND_EXTRACTION_NODE_DEFINITION
    )
    assert (
        extraction_node_definition.node_type_identifier
        == "AstroPhotoBackgroundExtractionV2"
    )
    assert extraction_node_definition.category_label_text.english_text_value == "Background"
    assert extraction_node_definition.category_label_text.chinese_text_value == "背景"
    assert [
        node_parameter_definition.declared_parameter_identifier
        for node_parameter_definition in extraction_node_definition.declared_parameter_descriptors
    ] == ["box_size"]
    assert (
        background_extraction.BACKGROUND_BOX_SIZE_PIXEL_PARAMETER.default_parameter_value
        == 128
    )
    assert [
        output_port_definition.node_port_identifier
        for output_port_definition in extraction_node_definition.declared_output_ports
    ] == ["result", "background"]
    assert any(
        isinstance(node_component_definition, SliderControlComponent)
        for node_component_definition in extraction_node_definition.declared_component_descriptors
    )
    assert any(
        isinstance(node_component_definition, NodePreviewComponent)
        for node_component_definition in extraction_node_definition.declared_component_descriptors
    )
    assert extraction_node_definition.batch_execution_policy is not None
    assert extraction_node_definition.batch_execution_policy.has_size_matching_requirement


@pytest.mark.parametrize(
    ("source_image_shape", "expected_box_dimensions"),
    [((130, 160), (128, 128)), ((30, 160), (30, 128)), ((130, 24), (128, 24))],
)
def test_mesh_uses_actual_width_and_height(create_image_node_context, monkeypatch, source_image_shape, expected_box_dimensions):
    """Bound each mesh dimension independently to its image axis."""
    recorded_box_dimensions = []

    def record_background_plane_call(
        source_image_plane, pixel_box_dimensions
    ):
        """Record requested box dimensions and return a zero background plane.

        Args:
            source_image_plane: Two-dimensional image plane being estimated.
            pixel_box_dimensions: Requested background mesh dimensions in pixels.

        Returns:
            Zero-valued background plane matching the source shape.
        """
        recorded_box_dimensions.append(pixel_box_dimensions)
        return numpy.zeros_like(source_image_plane)

    monkeypatch.setattr(
        background_extraction,
        "_estimate_background_plane",
        record_background_plane_call,
    )
    background_extraction.run_background_extraction_node(
        create_image_node_context(
            background_extraction.BACKGROUND_EXTRACTION_NODE_DEFINITION,
            numpy.ones(source_image_shape, dtype="f4"),
            {background_extraction.BACKGROUND_BOX_SIZE_PIXEL_PARAMETER: 128},
            exposure_time_seconds=60,
        )
    )
    assert recorded_box_dimensions == [expected_box_dimensions]
