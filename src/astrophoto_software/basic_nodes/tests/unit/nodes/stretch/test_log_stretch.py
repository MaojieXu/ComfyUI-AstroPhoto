"""Check direct log transfer, domain bounds, and NaN propagation."""

import numpy
import pytest

from astrophoto.nodes import (
    BatchExecutionPolicy,
    NodePreviewComponent,
    SliderControlComponent,
)
from astrophoto_software.basic_nodes.nodes.stretch.log_stretch import (
    LOG_SOURCE_IMAGE_INPUT,
    LOG_STRETCH_NODE_DEFINITION,
    LOG_STRETCH_STRENGTH_PARAMETER,
    LOG_STRETCHED_IMAGE_OUTPUT,
    stretch_log_image,
)


def test_uses_raw_pixels_without_clipping_and_preserves_nan():
    """Apply the unclipped log transfer while preserving NaN samples."""
    source_image_pixels = numpy.array(
        [numpy.nan, -0.5, 0.0, 1.0, 4.0], dtype=numpy.float32
    )
    actual_stretched_pixels = stretch_log_image(source_image_pixels, 1.0)
    assert numpy.isnan(actual_stretched_pixels[0])
    expected_stretched_pixels = numpy.log1p(
        source_image_pixels[1:].astype(numpy.float64)
    ) / numpy.log(2.0)
    numpy.testing.assert_allclose(
        actual_stretched_pixels[1:],
        expected_stretched_pixels,
        atol=1e-6,
    )
    assert actual_stretched_pixels.dtype == numpy.float32
    assert actual_stretched_pixels[1] < 0.0
    assert actual_stretched_pixels[-1] > 1.0


@pytest.mark.parametrize("invalid_pixel_value", [-0.25, -0.5])
def test_rejects_pixels_at_or_below_the_log_domain_boundary(
    invalid_pixel_value,
):
    """Reject pixels at or below the log-domain lower boundary.

    Args:
        invalid_pixel_value: Sample value expected to fail domain validation.
    """
    with pytest.raises(ValueError, match="domain"):
        stretch_log_image(
            numpy.array(
                [numpy.nan, invalid_pixel_value], dtype=numpy.float32
            ),
            4.0,
        )


def test_rejects_invalid_strength():
    """Reject non-positive or non-finite log strength values."""
    for invalid_strength_value in (0.0, -1.0, numpy.nan, numpy.inf):
        with pytest.raises(ValueError, match="strength"):
            stretch_log_image(
                numpy.array([0.5], dtype=numpy.float32),
                invalid_strength_value,
            )


def test_declaration_uses_strength_and_linear_display():
    """Declare one strength slider, linear preview, and normalized output range."""
    assert (
        LOG_STRETCH_NODE_DEFINITION.node_type_identifier == "AstroPhotoLogStretchV2"
    )
    assert (
        LOG_STRETCH_NODE_DEFINITION.category_label_text.english_text_value,
        LOG_STRETCH_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Stretch", "拉伸")
    assert LOG_STRETCH_NODE_DEFINITION.batch_execution_policy == BatchExecutionPolicy(
        LOG_SOURCE_IMAGE_INPUT
    )
    assert tuple(
        node_parameter_definition.declared_parameter_identifier
        for node_parameter_definition in LOG_STRETCH_NODE_DEFINITION.declared_parameter_descriptors
    ) == ("strength",)
    assert LOG_STRETCH_STRENGTH_PARAMETER.default_parameter_value == 100.0
    assert (
        LOG_STRETCH_NODE_DEFINITION.declared_component_descriptors[0].bound_parameter_descriptor
        == LOG_STRETCH_STRENGTH_PARAMETER
    )
    assert isinstance(
        LOG_STRETCH_NODE_DEFINITION.declared_component_descriptors[0],
        SliderControlComponent,
    )
    log_preview_component = LOG_STRETCH_NODE_DEFINITION.declared_component_descriptors[1]
    assert (
        isinstance(log_preview_component, NodePreviewComponent)
        and log_preview_component.is_linear_display_enabled is True
    )
    assert LOG_STRETCHED_IMAGE_OUTPUT.declared_display_range == (0.0, 1.0)
