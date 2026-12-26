"""Check absolute-pivot contrast and preservation of unclipped values and NaNs."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import NumberFieldControlComponent, SliderControlComponent
from astrophoto_software.basic_nodes.nodes.color.contrast import (
    CONTRAST_ADJUSTED_IMAGE_OUTPUT,
    CONTRAST_FACTOR_PARAMETER,
    CONTRAST_NODE_DEFINITION,
    PIVOT_LEVEL_PARAMETER,
    SOURCE_IMAGE_INPUT,
    change_image_contrast,
    run_contrast_node,
)


def test_contrast_uses_absolute_pivot_without_clipping():
    """Scale values around an absolute pivot while preserving out-of-range samples."""
    source_image_pixels = numpy.array(
        [-1.0, 0.25, 0.5, 0.75, 2.0, numpy.nan], dtype=numpy.float32
    )
    expected_image_pixels = numpy.array(
        [-2.5, 0.0, 0.5, 1.0, 3.5, numpy.nan], dtype=numpy.float32
    )

    actual_image_pixels = change_image_contrast(
        source_image_pixels, 2.0, 0.5
    )

    numpy.testing.assert_allclose(
        actual_image_pixels, expected_image_pixels, equal_nan=True
    )
    assert actual_image_pixels.dtype == numpy.float32
    numpy.testing.assert_allclose(
        change_image_contrast(source_image_pixels),
        source_image_pixels,
        equal_nan=True,
    )


def test_contrast_execute_uses_parameters_and_rejects_bayer_input(create_image_node_context):
    """Wire contrast parameters into execution and reject Bayer mosaics."""
    source_image_pixels = numpy.array(
        [[-1.0, 0.5, 2.0]], dtype=numpy.float32
    )
    node_execution_context = create_image_node_context(
        CONTRAST_NODE_DEFINITION,
        source_image_pixels,
        {CONTRAST_FACTOR_PARAMETER: 3.0, PIVOT_LEVEL_PARAMETER: 1.0},
        exposure_time_seconds=10,
    )
    run_contrast_node(node_execution_context)

    stored_result_pixels, stored_result_header = fits.getdata(
        node_execution_context.get_output_path(CONTRAST_ADJUSTED_IMAGE_OUTPUT), header=True
    )
    numpy.testing.assert_allclose(stored_result_pixels, [[-5.0, -0.5, 4.0]])
    assert stored_result_header["EXPTIME"] == 10
    with pytest.raises(ValueError, match="Debayer"):
        run_contrast_node(
            create_image_node_context(
                CONTRAST_NODE_DEFINITION,
                source_image_pixels,
                {CONTRAST_FACTOR_PARAMETER: 2.0, PIVOT_LEVEL_PARAMETER: 0.5},
                exposure_time_seconds=10,
                stored_bayer_pattern="RGGB",
            )
        )


def test_contrast_declaration_defaults_and_category():
    """Declare contrast defaults, projected controls, and color category."""
    assert CONTRAST_NODE_DEFINITION.node_type_identifier == "AstroPhotoContrastV2"
    assert (
        CONTRAST_NODE_DEFINITION.category_label_text.english_text_value,
        CONTRAST_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Color Adjustment", "调色")
    assert CONTRAST_FACTOR_PARAMETER.default_parameter_value == 1.0
    assert PIVOT_LEVEL_PARAMETER.default_parameter_value == 0.5
    assert [
        type(contrast_node_component)
        for contrast_node_component in CONTRAST_NODE_DEFINITION.declared_component_descriptors[:2]
    ] == [SliderControlComponent, NumberFieldControlComponent]
    assert (
        CONTRAST_NODE_DEFINITION.batch_execution_policy.batch_source_input
        is SOURCE_IMAGE_INPUT
    )
