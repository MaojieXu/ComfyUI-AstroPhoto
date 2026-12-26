"""Check strict thresholding, inversion, permanent NaN retention, and execution."""

import numpy
import pytest

from astrophoto.nodes import (
    NumberFieldControlComponent,
    ToggleControlComponent,
)
from astrophoto_software.basic_nodes.nodes.pixel_math.threshold_mask import (
    SHOULD_INVERT_MASK_PARAMETER,
    SOURCE_IMAGE_INPUT,
    THRESHOLD_LEVEL_PARAMETER,
    THRESHOLD_MASK_NODE_DEFINITION,
    THRESHOLD_MASK_RESULT_OUTPUT,
    create_threshold_mask,
)


def test_inverted_threshold_preserves_nan_and_selects_equal_samples():
    """Classify strict thresholds, invert selection, and preserve NaN samples."""
    source_image_pixels = numpy.array(
        [[-1.0, 0.5, 0.5001, 1.2], [numpy.nan, 2.0, 0.49, 1.0]],
        dtype=numpy.float32,
    )

    default_mask_pixels = create_threshold_mask(source_image_pixels)
    inverted_mask_pixels = create_threshold_mask(source_image_pixels, 0.5, True)
    custom_mask_pixels = create_threshold_mask(source_image_pixels, 1.5, False)

    numpy.testing.assert_allclose(
        default_mask_pixels,
        [[0.0, 0.0, 1.0, 1.0], [numpy.nan, 1.0, 0.0, 1.0]],
        equal_nan=True,
    )
    numpy.testing.assert_allclose(
        inverted_mask_pixels,
        [[1.0, 1.0, 0.0, 0.0], [numpy.nan, 0.0, 1.0, 0.0]],
        equal_nan=True,
    )
    numpy.testing.assert_allclose(
        custom_mask_pixels,
        [[0.0, 0.0, 0.0, 0.0], [numpy.nan, 1.0, 0.0, 0.0]],
        equal_nan=True,
    )
    assert default_mask_pixels.dtype == numpy.float32
    with pytest.raises(ValueError, match="monochrome"):
        create_threshold_mask(numpy.zeros((3, 2, 2), dtype=numpy.float32))


def test_threshold_mask_execute_and_declaration(run_image_filter):
    """Wire threshold parameters through execution and declare node controls."""
    source_image_pixels = numpy.array(
        [[numpy.nan, 1.0, 2.0], [0.5, 1.5, 0.2]], dtype=numpy.float32
    )
    threshold_mask_pixels = run_image_filter(
        THRESHOLD_MASK_NODE_DEFINITION, source_image_pixels, threshold=1.5, invert=True, stored_bayer_pattern="RGGB"
    )
    numpy.testing.assert_allclose(
        threshold_mask_pixels,
        [[numpy.nan, 1.0, 0.0], [1.0, 1.0, 1.0]],
        equal_nan=True,
    )
    assert (
        THRESHOLD_MASK_NODE_DEFINITION.node_type_identifier
        == "AstroPhotoThresholdMask"
    )
    assert (
        THRESHOLD_MASK_NODE_DEFINITION.category_label_text.english_text_value,
        THRESHOLD_MASK_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Channels & Math", "通道与运算")
    assert tuple(
        threshold_node_parameter.declared_parameter_identifier
        for threshold_node_parameter in THRESHOLD_MASK_NODE_DEFINITION.declared_parameter_descriptors
    ) == ("threshold", "invert")
    assert THRESHOLD_LEVEL_PARAMETER.default_parameter_value == 0.5
    assert SHOULD_INVERT_MASK_PARAMETER.default_parameter_value is False
    assert THRESHOLD_MASK_RESULT_OUTPUT.declared_display_range == (0.0, 1.0)
    assert [
        type(threshold_node_component)
        for threshold_node_component in THRESHOLD_MASK_NODE_DEFINITION.declared_component_descriptors[:2]
    ] == [NumberFieldControlComponent, ToggleControlComponent]
    assert (
        THRESHOLD_MASK_NODE_DEFINITION.batch_execution_policy.batch_source_input
        is SOURCE_IMAGE_INPUT
    )
