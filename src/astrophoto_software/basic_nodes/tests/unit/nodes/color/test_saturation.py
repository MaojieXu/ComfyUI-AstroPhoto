"""Check HSV saturation, NaN preservation, and finite color validation."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.nodes import SliderControlComponent
from astrophoto_software.basic_nodes.nodes.color.hsv import change_hsv_color_samples
from astrophoto_software.basic_nodes.nodes.color.saturation import (
    SATURATION_ADJUSTED_IMAGE_OUTPUT,
    SATURATION_NODE_DEFINITION,
    SATURATION_SCALE_FACTOR_PARAMETER,
    SOURCE_IMAGE_INPUT,
    run_saturation_node,
)


def test_saturation_uses_hsv_and_default_preserves_rgb():
    """Scale HSV saturation to zero and preserve default RGB samples."""
    source_image_pixels = numpy.array(
        [[[1.0, 0.2]], [[0.0, 0.2]], [[0.0, 0.2]]],
        dtype=numpy.float32,
    )

    grayscale_result_pixels = change_hsv_color_samples(source_image_pixels, saturation_scale_factor=0.0)

    numpy.testing.assert_allclose(
        grayscale_result_pixels[:, 0, 0],
        [1.0, 1.0, 1.0],
        atol=1e-6,
    )
    numpy.testing.assert_allclose(
        grayscale_result_pixels[:, 0, 1],
        [0.2, 0.2, 0.2],
        atol=1e-6,
    )
    numpy.testing.assert_allclose(
        change_hsv_color_samples(source_image_pixels),
        source_image_pixels,
        atol=1e-6,
    )


def test_saturation_preserves_nan_pixels():
    """Preserve pixels that contain any NaN channel during saturation change."""
    source_image_pixels = numpy.full(
        (3, 1, 2), 0.25, dtype=numpy.float32
    )
    source_image_pixels[:, 0, 0] = [0.4, numpy.nan, 0.2]

    actual_saturation_pixels = change_hsv_color_samples(source_image_pixels, saturation_scale_factor=0.0)

    assert numpy.isnan(actual_saturation_pixels[:, 0, 0]).all()
    numpy.testing.assert_allclose(
        actual_saturation_pixels[:, 0, 1],
        [0.25, 0.25, 0.25],
        atol=1e-6,
    )


@pytest.mark.parametrize("invalid_sample_value", [-0.01, 1.01, numpy.inf, -numpy.inf])
def test_saturation_rejects_colors_outside_unit_interval(invalid_sample_value):
    """Reject out-of-range samples, including infinities.

    Args:
        invalid_sample_value: Non-unit sample value expected to fail validation.
    """
    source_image_pixels = numpy.full(
        (3, 2, 2), invalid_sample_value, dtype=numpy.float32
    )
    with pytest.raises(ValueError, match="finite RGB"):
        change_hsv_color_samples(source_image_pixels)


def test_saturation_rejects_monochrome_and_bayer_inputs(create_image_node_context):
    """Reject monochrome arrays and undebayered Bayer mosaics."""
    with pytest.raises(ValueError, match="RGB"):
        change_hsv_color_samples(numpy.full((2, 2), 0.5, dtype=numpy.float32))

    source_image_pixels = numpy.full(
        (3, 2, 2), 0.5, dtype=numpy.float32
    )
    with pytest.raises(ValueError, match="Debayer"):
        run_saturation_node(
            create_image_node_context(
                SATURATION_NODE_DEFINITION,
                source_image_pixels,
                {SATURATION_SCALE_FACTOR_PARAMETER: 1.0},
                exposure_time_seconds=30,
                stored_bayer_pattern="RGGB",
            )
        )


def test_saturation_execute_wires_parameter_and_saves_header(create_image_node_context):
    """Wire saturation parameters through execution and preserve FITS headers."""
    source_image_pixels = numpy.array(
        [[[1.0]], [[0.0]], [[0.0]]], dtype=numpy.float32
    )
    node_execution_context = create_image_node_context(
        SATURATION_NODE_DEFINITION, source_image_pixels, {SATURATION_SCALE_FACTOR_PARAMETER: 0.0}, exposure_time_seconds=30
    )
    run_saturation_node(node_execution_context)
    stored_result_pixels, stored_result_header = fits.getdata(
        node_execution_context.get_output_path(SATURATION_ADJUSTED_IMAGE_OUTPUT), header=True
    )

    numpy.testing.assert_allclose(stored_result_pixels, numpy.ones_like(source_image_pixels), atol=1e-6)
    assert stored_result_header["EXPTIME"] == 30
    assert SATURATION_NODE_DEFINITION.node_type_identifier == "AstroPhotoSaturationV2"
    assert (
        SATURATION_NODE_DEFINITION.category_label_text.english_text_value,
        SATURATION_NODE_DEFINITION.category_label_text.chinese_text_value,
    ) == ("Color Adjustment", "调色")
    assert SATURATION_SCALE_FACTOR_PARAMETER.default_parameter_value == 1.0
    assert (
        SATURATION_NODE_DEFINITION.batch_execution_policy.batch_source_input
        is SOURCE_IMAGE_INPUT
    )
    assert isinstance(
        SATURATION_NODE_DEFINITION.declared_component_descriptors[0],
        SliderControlComponent,
    )
