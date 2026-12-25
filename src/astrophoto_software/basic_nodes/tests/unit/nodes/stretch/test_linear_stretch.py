"""Check manual linear mapping, clipping, and NaN propagation."""

import numpy
import pytest

from astrophoto.nodes import (
    BatchExecutionPolicy,
    NodePreviewComponent,
    NumberFieldControlComponent,
)
from astrophoto_software.basic_nodes.nodes.stretch.linear_stretch import (
    LINEAR_BLACK_LEVEL_PARAMETER,
    LINEAR_SOURCE_IMAGE_INPUT,
    LINEAR_STRETCH_NODE_DEFINITION,
    LINEAR_STRETCHED_IMAGE_OUTPUT,
    LINEAR_WHITE_LEVEL_PARAMETER,
    stretch_linear_image,
)


def test_maps_physical_bounds_without_clipping_and_preserves_nan():
    """Map samples linearly without clipping values outside the bounds."""
    source_image_pixels = numpy.array(
        [numpy.nan, -0.5, 0.25, 1.125, 2.0, 4.0], dtype=numpy.float32
    )
    numpy.testing.assert_array_equal(
        stretch_linear_image(
            source_image_pixels.copy(),
            LINEAR_BLACK_LEVEL_PARAMETER.default_parameter_value,
            LINEAR_WHITE_LEVEL_PARAMETER.default_parameter_value,
        ),
        source_image_pixels,
    )

    actual_mapped_pixels = stretch_linear_image(
        source_image_pixels, 0.25, 2.0
    )
    assert numpy.isnan(actual_mapped_pixels[0])
    numpy.testing.assert_allclose(
        actual_mapped_pixels[1:],
        (source_image_pixels[1:].astype(numpy.float64) - 0.25) / 1.75,
        atol=1e-6,
    )
    assert actual_mapped_pixels.dtype == numpy.float32
    assert actual_mapped_pixels[1] < 0.0
    assert actual_mapped_pixels[-1] > 1.0


@pytest.mark.parametrize(
    ("black_level_value", "white_level_value"),
    [
        (0.5, 0.5),
        (1.0, 0.0),
        (numpy.nan, 1.0),
        (0.0, numpy.inf),
    ],
)
def test_rejects_invalid_bounds(black_level_value, white_level_value):
    """Reject non-finite or reversed linear mapping bounds.

    Args:
        black_level_value: Candidate lower mapping level.
        white_level_value: Candidate upper mapping level.
    """
    with pytest.raises(ValueError, match="finite"):
        stretch_linear_image(
            numpy.array([0.5], dtype=numpy.float32),
            black_level_value,
            white_level_value,
        )


def test_declaration_uses_manual_bounds_and_linear_display():
    """Declare manual black/white fields, linear preview, and output range."""
    assert (
        LINEAR_STRETCH_NODE_DEFINITION.node_type_identifier
        == "AstroPhotoLinearStretchV2"
    )
    assert (
        LINEAR_STRETCH_NODE_DEFINITION.category_label_text.english_text_value,
        LINEAR_STRETCH_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Stretch", "拉伸")
    assert LINEAR_STRETCH_NODE_DEFINITION.batch_execution_policy == BatchExecutionPolicy(
        LINEAR_SOURCE_IMAGE_INPUT
    )
    assert tuple(
        node_parameter_definition.declared_parameter_identifier
        for node_parameter_definition in LINEAR_STRETCH_NODE_DEFINITION.declared_parameter_descriptors
    ) == ("black", "white")
    assert (
        LINEAR_BLACK_LEVEL_PARAMETER.default_parameter_value == 0.0
        and LINEAR_WHITE_LEVEL_PARAMETER.default_parameter_value == 1.0
    )
    assert [
        view_component_definition.bound_parameter_descriptor
        for view_component_definition in LINEAR_STRETCH_NODE_DEFINITION.declared_component_descriptors[:2]
    ] == [LINEAR_BLACK_LEVEL_PARAMETER, LINEAR_WHITE_LEVEL_PARAMETER]
    assert all(
        isinstance(view_component_definition, NumberFieldControlComponent)
        for view_component_definition in LINEAR_STRETCH_NODE_DEFINITION.declared_component_descriptors[:2]
    )
    linear_preview_component = LINEAR_STRETCH_NODE_DEFINITION.declared_component_descriptors[2]
    assert (
        isinstance(linear_preview_component, NodePreviewComponent)
        and linear_preview_component.is_linear_display_enabled is True
    )
    assert LINEAR_STRETCHED_IMAGE_OUTPUT.declared_display_range == (0.0, 1.0)
