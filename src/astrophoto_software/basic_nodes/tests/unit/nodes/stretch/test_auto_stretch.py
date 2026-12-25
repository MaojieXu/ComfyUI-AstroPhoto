"""Check shared-interval automatic stretching and invalid-input failure."""

import numpy
import pytest

from astrophoto.nodes import BatchExecutionPolicy, NodePreviewComponent
from astrophoto_software.basic_nodes.nodes.stretch.auto_stretch import (
    AUTO_STRETCH_NODE_DEFINITION,
    AUTO_STRETCHED_IMAGE_OUTPUT,
    SOURCE_IMAGE_INPUT,
    stretch_auto_image,
)


def test_uses_zscale_clip_and_asinh_while_preserving_nan():
    """Map finite samples through ZScale and asinh while preserving NaN."""
    source_image_pixels = numpy.array(
        [[-2.0, 0.0, numpy.nan, 8.0, 2.0]], dtype=numpy.float32
    )
    actual_stretched_pixels = stretch_auto_image(source_image_pixels)

    mapped_display_pixels = numpy.array(
        [0.0, 0.2, numpy.nan, 1.0, 0.4], dtype=numpy.float32
    )
    expected_transformed_pixels = numpy.arcsinh(
        10.0 * mapped_display_pixels.astype(numpy.float64)
    ) / numpy.arcsinh(10.0)
    finite_sample_positions = numpy.isfinite(mapped_display_pixels)
    numpy.testing.assert_allclose(
        actual_stretched_pixels[0, finite_sample_positions],
        expected_transformed_pixels[finite_sample_positions],
        atol=1e-6,
    )
    assert numpy.isnan(actual_stretched_pixels[0, 2])
    assert actual_stretched_pixels.dtype == numpy.float32
    assert actual_stretched_pixels[0, 0] == 0.0
    assert actual_stretched_pixels[0, 3] == 1.0


def test_rgb_channels_share_one_interval_across_all_finite_pixels():
    """Map every RGB channel with one shared finite-sample interval."""
    source_image_pixels = numpy.full(
        (3, 1, 4), numpy.nan, dtype=numpy.float32
    )
    source_image_pixels[0, 0, 0] = -2.0
    source_image_pixels[1, 0, 1] = 0.0
    source_image_pixels[2, 0, 2] = 8.0
    source_image_pixels[2, 0, 3] = 2.0
    actual_stretched_pixels = stretch_auto_image(source_image_pixels)

    mapped_display_pixels = numpy.full_like(source_image_pixels, numpy.nan)
    mapped_display_pixels[0, 0, 0] = 0.0
    mapped_display_pixels[1, 0, 1] = 0.2
    mapped_display_pixels[2, 0, 2] = 1.0
    mapped_display_pixels[2, 0, 3] = 0.4
    expected_transformed_pixels = numpy.arcsinh(
        10.0 * mapped_display_pixels.astype(numpy.float64)
    ) / numpy.arcsinh(10.0)
    finite_sample_positions = numpy.isfinite(mapped_display_pixels)
    numpy.testing.assert_allclose(
        actual_stretched_pixels[finite_sample_positions],
        expected_transformed_pixels[finite_sample_positions],
        atol=1e-6,
    )
    numpy.testing.assert_array_equal(
        numpy.isnan(actual_stretched_pixels),
        numpy.isnan(mapped_display_pixels),
    )
    assert actual_stretched_pixels.shape == source_image_pixels.shape
    assert actual_stretched_pixels.dtype == numpy.float32


def test_rejects_images_without_valid_or_varying_finite_pixels():
    """Reject images with no finite pixels or a constant ZScale interval."""
    with pytest.raises(ValueError, match="finite pixel"):
        stretch_auto_image(
            numpy.full((2, 2), numpy.nan, dtype=numpy.float32)
        )
    with pytest.raises(ValueError, match="constant"):
        stretch_auto_image(
            numpy.array(
                [[3.0, numpy.nan], [3.0, 3.0]], dtype=numpy.float32
            )
        )


def test_declaration_has_no_parameters_and_linear_display():
    """Declare a parameterless automatic stretch node with linear preview."""
    assert AUTO_STRETCH_NODE_DEFINITION.node_type_identifier == "AstroPhotoAutoStretch"
    assert (
        AUTO_STRETCH_NODE_DEFINITION.category_label_text.english_text_value,
        AUTO_STRETCH_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Stretch", "拉伸")
    assert AUTO_STRETCH_NODE_DEFINITION.batch_execution_policy == BatchExecutionPolicy(
        SOURCE_IMAGE_INPUT
    )
    assert AUTO_STRETCH_NODE_DEFINITION.declared_parameter_descriptors == ()
    assert len(AUTO_STRETCH_NODE_DEFINITION.declared_component_descriptors) == 1
    auto_stretch_preview_component = (
        AUTO_STRETCH_NODE_DEFINITION.declared_component_descriptors[0]
    )
    assert isinstance(auto_stretch_preview_component, NodePreviewComponent)
    assert (
        auto_stretch_preview_component.default_preview_port
        == AUTO_STRETCHED_IMAGE_OUTPUT
    )
    assert auto_stretch_preview_component.is_linear_display_enabled is True
    assert AUTO_STRETCHED_IMAGE_OUTPUT.declared_display_range == (0.0, 1.0)
