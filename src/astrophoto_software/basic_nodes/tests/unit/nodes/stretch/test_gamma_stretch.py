"""Check direct gamma curve, domain validation, and NaN propagation."""

import numpy
import pytest

from astrophoto.nodes import (
    BatchExecutionPolicy,
    NodePreviewComponent,
    SliderControlComponent,
)
from astrophoto_software.basic_nodes.nodes.stretch.gamma_stretch import (
    GAMMA_SOURCE_IMAGE_INPUT,
    GAMMA_STRETCH_FACTOR_PARAMETER,
    GAMMA_STRETCH_NODE_DEFINITION,
    GAMMA_STRETCHED_IMAGE_OUTPUT,
    stretch_gamma_image,
)


def test_uses_reciprocal_gamma_and_preserves_nan_negatives_and_highlights():
    """Apply reciprocal gamma while preserving NaN, negative, and highlight values."""
    identity_source_pixels = numpy.array(
        [numpy.nan, -2.0, 0.25, 4.0], dtype=numpy.float32
    )
    numpy.testing.assert_array_equal(
        stretch_gamma_image(
            identity_source_pixels.copy(),
            GAMMA_STRETCH_FACTOR_PARAMETER.default_parameter_value,
        ),
        identity_source_pixels,
    )

    source_image_pixels = numpy.array(
        [numpy.nan, 0.25, 4.0], dtype=numpy.float32
    )
    actual_stretched_pixels = stretch_gamma_image(source_image_pixels, 4.0)
    assert numpy.isnan(actual_stretched_pixels[0])
    numpy.testing.assert_allclose(
        actual_stretched_pixels[1:],
        numpy.power(source_image_pixels[1:].astype(numpy.float64), 0.25),
        atol=1e-6,
    )
    assert actual_stretched_pixels.dtype == numpy.float32
    assert actual_stretched_pixels[-1] > 1.0

    integer_power_pixels = stretch_gamma_image(
        numpy.array([-2.0, 4.0], dtype=numpy.float32), 0.5
    )
    numpy.testing.assert_allclose(
        integer_power_pixels, [4.0, 16.0], atol=1e-6
    )


def test_rejects_negative_pixels_for_noninteger_exponent_and_invalid_gamma():
    """Reject invalid gamma values and negative pixels for fractional powers."""
    with pytest.raises(ValueError, match="domain"):
        stretch_gamma_image(
            numpy.array([numpy.nan, -1.0, 4.0], dtype=numpy.float32),
            2.0,
        )
    for invalid_gamma_value in (0.0, -1.0, numpy.nan, numpy.inf):
        with pytest.raises(ValueError, match="gamma"):
            stretch_gamma_image(
                numpy.array([0.5], dtype=numpy.float32),
                invalid_gamma_value,
            )


def test_declaration_uses_gamma_and_linear_display():
    """Declare one gamma slider, linear preview, and normalized output range."""
    assert (
        GAMMA_STRETCH_NODE_DEFINITION.node_type_identifier
        == "AstroPhotoGammaStretchV2"
    )
    assert (
        GAMMA_STRETCH_NODE_DEFINITION.category_label_text.english_text_value,
        GAMMA_STRETCH_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Stretch", "拉伸")
    assert GAMMA_STRETCH_NODE_DEFINITION.batch_execution_policy == BatchExecutionPolicy(
        GAMMA_SOURCE_IMAGE_INPUT
    )
    assert tuple(
        node_parameter_definition.declared_parameter_identifier
        for node_parameter_definition in GAMMA_STRETCH_NODE_DEFINITION.declared_parameter_descriptors
    ) == ("gamma",)
    assert GAMMA_STRETCH_FACTOR_PARAMETER.default_parameter_value == 1.0
    assert (
        GAMMA_STRETCH_NODE_DEFINITION.declared_component_descriptors[0].bound_parameter_descriptor
        == GAMMA_STRETCH_FACTOR_PARAMETER
    )
    assert isinstance(
        GAMMA_STRETCH_NODE_DEFINITION.declared_component_descriptors[0],
        SliderControlComponent,
    )
    gamma_preview_component = GAMMA_STRETCH_NODE_DEFINITION.declared_component_descriptors[1]
    assert (
        isinstance(gamma_preview_component, NodePreviewComponent)
        and gamma_preview_component.is_linear_display_enabled is True
    )
    assert GAMMA_STRETCHED_IMAGE_OUTPUT.declared_display_range == (0.0, 1.0)
