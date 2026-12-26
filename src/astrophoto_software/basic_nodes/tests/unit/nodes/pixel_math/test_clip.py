"""Check clipping bounds, NaN handling, and execution."""

import numpy
import pytest
from hypothesis import given, settings, strategies

from astrophoto.nodes import NumberFieldControlComponent
from astrophoto_software.basic_nodes.nodes.pixel_math.clip import (
    CLIP_NODE_DEFINITION,
    MAXIMUM_CLIP_VALUE_PARAMETER,
    MINIMUM_CLIP_VALUE_PARAMETER,
    SOURCE_IMAGE_INPUT,
    apply_sample_clipping,
)


@settings(derandomize=True, max_examples=48)
@given(
    strategies.lists(
        strategies.floats(-100, 100, width=32), min_size=1, max_size=40
    ),
    strategies.integers(-10, 10),
    strategies.integers(-10, 10),
)
def test_clip_obeys_both_bounds_and_preserves_the_source(
    source_sample_values, first_bound_value, second_bound_value
):
    """Clip finite samples to sorted bounds without mutating the source array.

    Args:
        source_sample_values: Generated finite sample values for clipping.
        first_bound_value: First generated integer bound endpoint.
        second_bound_value: Second generated integer bound endpoint.
    """
    (
        lower_clip_bound,
        upper_clip_bound,
    ) = sorted((first_bound_value, second_bound_value))
    source_image_pixels = numpy.array(source_sample_values, dtype=numpy.float32)
    expected_clipped_values = [
        max(lower_clip_bound, min(upper_clip_bound, expected_sample_value))
        for expected_sample_value in source_sample_values
    ]

    actual_clipped_pixels = apply_sample_clipping(
        source_image_pixels, lower_clip_bound, upper_clip_bound
    )

    assert actual_clipped_pixels.dtype == numpy.float32
    numpy.testing.assert_array_equal(
        actual_clipped_pixels, expected_clipped_values
    )
    numpy.testing.assert_array_equal(source_image_pixels, source_sample_values)


def test_clip_defaults_and_custom_bounds_preserve_nan():
    """Apply default and custom bounds while preserving missing NaN samples."""
    source_image_pixels = numpy.array(
        [-2.0, -0.1, 0.0, 0.25, 1.0, 1.5, numpy.nan], dtype=numpy.float32
    )

    default_clipped_pixels = apply_sample_clipping(source_image_pixels)
    custom_clipped_pixels = apply_sample_clipping(
        source_image_pixels, -1.0, 2.0
    )

    numpy.testing.assert_allclose(
        default_clipped_pixels,
        [0.0, 0.0, 0.0, 0.25, 1.0, 1.0, numpy.nan],
        equal_nan=True,
    )
    numpy.testing.assert_allclose(
        custom_clipped_pixels,
        [-1.0, -0.1, 0.0, 0.25, 1.0, 1.5, numpy.nan],
        equal_nan=True,
    )
    assert default_clipped_pixels.dtype == numpy.float32
    assert custom_clipped_pixels.dtype == numpy.float32
    with pytest.raises(ValueError, match="must not exceed"):
        apply_sample_clipping(source_image_pixels, 2.0, 1.0)


def test_clip_execute_and_declaration(run_image_filter):
    """Wire clip parameters through execution and declare projected controls."""
    source_image_pixels = numpy.array(
        [[-3.0, 0.5], [4.0, numpy.nan]], dtype=numpy.float32
    )
    clipped_image_pixels = run_image_filter(
        CLIP_NODE_DEFINITION, source_image_pixels, minimum=-1.0, maximum=2.0, stored_bayer_pattern="RGGB"
    )
    numpy.testing.assert_allclose(
        clipped_image_pixels,
        [[-1.0, 0.5], [2.0, numpy.nan]],
        equal_nan=True,
    )
    assert CLIP_NODE_DEFINITION.node_type_identifier == "AstroPhotoClip"
    assert (
        CLIP_NODE_DEFINITION.category_label_text.english_text_value,
        CLIP_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Channels & Math", "通道与运算")
    assert MINIMUM_CLIP_VALUE_PARAMETER.default_parameter_value == 0.0
    assert MAXIMUM_CLIP_VALUE_PARAMETER.default_parameter_value == 1.0
    assert [
        type(clip_control_component)
        for clip_control_component in CLIP_NODE_DEFINITION.declared_component_descriptors[:2]
    ] == [NumberFieldControlComponent, NumberFieldControlComponent]
    assert (
        CLIP_NODE_DEFINITION.batch_execution_policy.batch_source_input
        is SOURCE_IMAGE_INPUT
    )
