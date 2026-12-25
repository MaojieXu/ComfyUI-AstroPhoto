"""Check per-plane photutils background extraction and mesh dimensions."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import (
    NodeExecutionContext,
    NodePreviewComponent,
    SliderControlComponent,
)
from astrophoto_software.basic_nodes.environment import BasicNodesEnvironment
from astrophoto_software.basic_nodes.nodes.background import (
    background_extraction,
)


def _create_node_context(
    temporary_directory_path,
    source_image_pixels,
    box_size_pixels=8,
    has_bayer_pattern=False,
):
    """Build a node context with a synthetic FITS input and output destinations.

    Args:
        temporary_directory_path: Pytest temporary directory receiving generated files.
        source_image_pixels: Float32 source image samples written to the input FITS file.
        box_size_pixels: Background mesh box limit in pixels.
        has_bayer_pattern: Whether to write a Bayer pattern marker to the FITS header.

    Returns:
        Node context configured with the source input and generated output paths.
    """
    source_fits_path = temporary_directory_path / "input.fits"
    fits_header_values = fits.Header(
        {"ROWORDER": "TOP-DOWN", "EXPTIME": 60}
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
            background_extraction.SOURCE_IMAGE_INPUT: source_fits_path,
            background_extraction.BACKGROUND_BOX_SIZE_PIXEL_PARAMETER: box_size_pixels,
        },
        {
            background_extraction.BACKGROUND_SUBTRACTED_IMAGE_OUTPUT: (
                temporary_directory_path / "result.fits",
            ),
            background_extraction.ESTIMATED_BACKGROUND_IMAGE_OUTPUT: (
                temporary_directory_path / "background.fits",
            ),
        },
        BasicNodesEnvironment(),
        lambda: None,
    )


def test_background_extraction_removes_each_plane_model_and_preserves_nan(
    tmp_path,
):
    """Subtract each estimated plane model while preserving NaN samples."""
    plane_background_levels = numpy.asarray(
        [-0.25, 0.75, 2.0], dtype=numpy.float32
    )
    source_image_pixels = numpy.broadcast_to(
        plane_background_levels[:, None, None], (3, 16, 16)
    ).copy()
    source_image_pixels[:, 8, 8] += 5.0
    source_image_pixels[:, 0, 0] = numpy.nan
    node_execution_context = _create_node_context(
        tmp_path, source_image_pixels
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


def test_box_size_preserves_input_pixels(tmp_path):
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
    node_execution_context = _create_node_context(
        tmp_path, source_image_pixels, box_size_pixels=16
    )
    background_extraction.run_background_extraction_node(node_execution_context)

    estimated_background_image = fits.getdata(
        node_execution_context.get_output_path(
            background_extraction.ESTIMATED_BACKGROUND_IMAGE_OUTPUT
        )
    )
    (
        _unused_subtracted_pixels,
        smaller_background_image,
    ) = background_extraction.compute_background_subtraction(
        source_image_pixels, pixel_box_limit_pixels=8
    )
    (
        _unused_subtracted_pixels,
        expected_background_image,
    ) = background_extraction.compute_background_subtraction(
        source_image_pixels, pixel_box_limit_pixels=16
    )
    numpy.testing.assert_allclose(
        estimated_background_image, expected_background_image, atol=1e-6
    )
    assert not numpy.allclose(estimated_background_image, smaller_background_image)


def test_background_extraction_rejects_bayer_and_invalid_inputs(tmp_path):
    """Reject Bayer mosaics, non-RGB shapes, and non-positive box sizes."""
    source_image_pixels = numpy.ones((8, 8), dtype=numpy.float32)
    with pytest.raises(ValueError, match="Debayer"):
        background_extraction.run_background_extraction_node(
            _create_node_context(
                tmp_path, source_image_pixels, has_bayer_pattern=True
            )
        )
    with pytest.raises(ValueError, match="grayscale or RGB"):
        background_extraction.compute_background_subtraction(
            numpy.ones((2, 8, 8), dtype=numpy.float32)
        )
    with pytest.raises(ValueError, match="positive"):
        background_extraction.compute_background_subtraction(
            source_image_pixels, pixel_box_limit_pixels=0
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


def test_mesh_uses_actual_width_and_height(tmp_path, monkeypatch):
    """Pass a square mesh bounded by both actual image dimensions."""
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
        _create_node_context(
            tmp_path,
            numpy.ones((130, 160), dtype="f4"),
            box_size_pixels=128,
        )
    )
    assert recorded_box_dimensions == [(128, 128)]
