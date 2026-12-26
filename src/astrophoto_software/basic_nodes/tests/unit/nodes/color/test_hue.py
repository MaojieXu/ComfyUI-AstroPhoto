"""Check HSV hue rotation, NaN preservation, and finite color validation."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import SliderControlComponent
from astrophoto_software.basic_nodes.nodes.color.hsv import change_hsv_color_samples
from astrophoto_software.basic_nodes.nodes.color.hue import (
    HUE_ADJUSTED_IMAGE_OUTPUT,
    HUE_NODE_DEFINITION,
    HUE_ROTATION_DEGREES_PARAMETER,
    SOURCE_IMAGE_INPUT,
    run_hue_node,
)


def test_hue_rotates_rgb_wheel_by_degrees():
    """Rotate pure red, green, and blue vectors by the requested degree angle."""
    source_image_pixels = numpy.array(
        [[[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]], [[0.0, 0.0, 1.0]]],
        dtype=numpy.float32,
    )
    expected_image_pixels = numpy.array(
        [[[0.0, 0.0, 1.0]], [[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]]],
        dtype=numpy.float32,
    )

    actual_image_pixels = change_hsv_color_samples(source_image_pixels, hue_rotation_degrees=120.0)

    numpy.testing.assert_allclose(
        actual_image_pixels, expected_image_pixels, atol=1e-6
    )
    numpy.testing.assert_allclose(
        change_hsv_color_samples(source_image_pixels, hue_rotation_degrees=0.0),
        source_image_pixels,
        atol=1e-6,
    )
    numpy.testing.assert_allclose(
        change_hsv_color_samples(source_image_pixels[:, :, :1], hue_rotation_degrees=-120.0)[:, 0, 0],
        [0.0, 0.0, 1.0],
        atol=1e-6,
    )


def test_hue_preserves_nan_pixels_and_rejects_invalid_colors():
    """Preserve NaN pixels and reject non-RGB or out-of-range finite colors."""
    source_image_pixels = numpy.full(
        (3, 1, 2), 0.25, dtype=numpy.float32
    )
    source_image_pixels[:, 0, 0] = [0.4, numpy.nan, 0.2]
    actual_image_pixels = change_hsv_color_samples(source_image_pixels, hue_rotation_degrees=90.0)

    assert numpy.isnan(actual_image_pixels[:, 0, 0]).all()
    assert numpy.isfinite(actual_image_pixels[:, 0, 1]).all()
    with pytest.raises(ValueError, match="RGB"):
        change_hsv_color_samples(numpy.full((2, 2), 0.5, dtype=numpy.float32))
    with pytest.raises(ValueError, match="finite RGB"):
        change_hsv_color_samples(numpy.full((3, 2, 2), 1.1, dtype=numpy.float32))


def test_hue_execute_and_declaration(create_image_node_context):
    """Wire hue parameters through execution and declare the node controls."""
    source_image_pixels = numpy.array(
        [[[1.0]], [[0.0]], [[0.0]]], dtype=numpy.float32
    )
    node_execution_context = create_image_node_context(
        HUE_NODE_DEFINITION, source_image_pixels, {HUE_ROTATION_DEGREES_PARAMETER: 120.0}, exposure_time_seconds=30
    )
    run_hue_node(node_execution_context)

    numpy.testing.assert_allclose(
        fits.getdata(node_execution_context.get_output_path(HUE_ADJUSTED_IMAGE_OUTPUT))[:, 0, 0],
        [0.0, 1.0, 0.0],
        atol=1e-6,
    )
    with pytest.raises(ValueError, match="Debayer"):
        run_hue_node(
            create_image_node_context(
                HUE_NODE_DEFINITION,
                source_image_pixels,
                {HUE_ROTATION_DEGREES_PARAMETER: 0.0},
                exposure_time_seconds=30,
                stored_bayer_pattern="RGGB",
            )
        )
    assert HUE_NODE_DEFINITION.node_type_identifier == "AstroPhotoHue"
    assert (
        HUE_NODE_DEFINITION.category_label_text.english_text_value,
        HUE_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Color Adjustment", "调色")
    assert HUE_ROTATION_DEGREES_PARAMETER.default_parameter_value == 0.0
    assert isinstance(HUE_NODE_DEFINITION.declared_component_descriptors[0], SliderControlComponent)
    assert (
        HUE_NODE_DEFINITION.batch_execution_policy.batch_source_input
        is SOURCE_IMAGE_INPUT
    )


def test_hue_does_not_mix_rows_at_strip_boundary():
    """Keep hue adjustment independent across bounded processing strips."""
    source_image_pixels = numpy.zeros((3, 257, 2), dtype=numpy.float32)
    source_image_pixels[0, 255] = 1
    source_image_pixels[1, 256] = 1
    actual_hue_pixels = change_hsv_color_samples(source_image_pixels, hue_rotation_degrees=120)
    numpy.testing.assert_allclose(
        actual_hue_pixels[:, 255:, :],
        numpy.roll(source_image_pixels[:, 255:, :], 1, axis=0),
        atol=1e-6,
    )
