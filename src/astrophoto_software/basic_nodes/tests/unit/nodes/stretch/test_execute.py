"""Check stretch controls, execution wiring, NaN propagation, and Bayer rejection."""

import numpy
import pytest

from astrophoto.nodes import BatchExecutionPolicy, NodePreviewComponent, SliderControlComponent
from astrophoto_software.basic_nodes.nodes.stretch import (
    asinh_stretch,
    auto_stretch,
    gamma_stretch,
    linear_stretch,
    log_stretch,
)


@pytest.mark.parametrize(
    ("stretch_node_definition", "expected_node_type", "source_image_port", "result_image_port",
     "slider_parameter_descriptor", "expected_parameter_id", "expected_default_value"),
    [
        pytest.param(
            asinh_stretch.ASINH_STRETCH_NODE_DEFINITION, "AstroPhotoAsinhStretchV2",
            asinh_stretch.SOURCE_IMAGE_INPUT, asinh_stretch.ASINH_STRETCHED_IMAGE_OUTPUT,
            asinh_stretch.ASINH_STRETCH_STRENGTH_PARAMETER, "strength", 10.0, id="asinh",
        ),
        pytest.param(
            gamma_stretch.GAMMA_STRETCH_NODE_DEFINITION, "AstroPhotoGammaStretchV2",
            gamma_stretch.SOURCE_IMAGE_INPUT, gamma_stretch.GAMMA_STRETCHED_IMAGE_OUTPUT,
            gamma_stretch.GAMMA_STRETCH_FACTOR_PARAMETER, "gamma", 1.0, id="gamma",
        ),
        pytest.param(
            log_stretch.LOG_STRETCH_NODE_DEFINITION, "AstroPhotoLogStretchV2",
            log_stretch.SOURCE_IMAGE_INPUT, log_stretch.LOG_STRETCHED_IMAGE_OUTPUT,
            log_stretch.LOG_STRETCH_STRENGTH_PARAMETER, "strength", 100.0, id="log",
        ),
    ],
)
def test_single_slider_declaration_uses_linear_display(
    stretch_node_definition, expected_node_type, source_image_port, result_image_port,
    slider_parameter_descriptor, expected_parameter_id, expected_default_value,
):
    """Bind the intended slider and batch input while keeping a linear preview of the result."""
    assert stretch_node_definition.node_type_identifier == expected_node_type
    stretch_category_label = stretch_node_definition.category_label_text
    assert (stretch_category_label.english_text_value, stretch_category_label.chinese_text_value) == ("Stretch", "拉伸")
    assert stretch_node_definition.batch_execution_policy == BatchExecutionPolicy(source_image_port)
    assert stretch_node_definition.declared_output_ports == (result_image_port,)
    assert stretch_node_definition.declared_parameter_descriptors == (slider_parameter_descriptor,)
    assert slider_parameter_descriptor.declared_parameter_identifier == expected_parameter_id
    assert slider_parameter_descriptor.default_parameter_value == expected_default_value
    slider_control_component, stretch_preview_component = stretch_node_definition.declared_component_descriptors
    assert isinstance(slider_control_component, SliderControlComponent)
    assert slider_control_component.bound_parameter_descriptor is slider_parameter_descriptor
    assert isinstance(stretch_preview_component, NodePreviewComponent)
    assert stretch_preview_component.is_linear_display_enabled is True
    assert result_image_port.declared_display_range == (0.0, 1.0)


@pytest.mark.parametrize(
    (
        "stretch_node_definition",
        "node_parameter_overrides",
        "expected_transform_function",
    ),
    [
        (
            linear_stretch.LINEAR_STRETCH_NODE_DEFINITION,
            {"black": 0.25, "white": 2.0},
            lambda source_image_pixels: (source_image_pixels - 0.25) / 1.75,
        ),
        (
            asinh_stretch.ASINH_STRETCH_NODE_DEFINITION,
            {"strength": 5.0},
            lambda source_image_pixels: numpy.arcsinh(5.0 * source_image_pixels) / numpy.arcsinh(5.0),
        ),
        (
            gamma_stretch.GAMMA_STRETCH_NODE_DEFINITION,
            {"gamma": 4.0},
            lambda source_image_pixels: numpy.power(source_image_pixels, 0.25),
        ),
        (
            log_stretch.LOG_STRETCH_NODE_DEFINITION,
            {"strength": 4.0},
            lambda source_image_pixels: numpy.log1p(4.0 * source_image_pixels) / numpy.log(5.0),
        ),
    ],
)
def test_manual_execute_preserves_nan_without_clipping(
    run_image_filter,
    stretch_node_definition,
    node_parameter_overrides,
    expected_transform_function,
):
    """Apply manual stretch nodes without clipping and preserve NaN samples.

    Args:
        run_image_filter: Execute the declared backend on an isolated copy of the source.
        stretch_node_definition: Stretch node with its registered ports and parameters.
        node_parameter_overrides: Representative non-default node parameter values.
        expected_transform_function: Independent expected transfer formula.
    """
    source_image_pixels = numpy.array(
        [numpy.nan, 0.25, 2.0], dtype=numpy.float32
    )
    actual_result_pixels = run_image_filter(
        stretch_node_definition,
        source_image_pixels,
        **node_parameter_overrides,
    )
    assert numpy.isnan(actual_result_pixels[0])
    numpy.testing.assert_allclose(
        actual_result_pixels[1:],
        expected_transform_function(source_image_pixels[1:].astype(numpy.float64)),
        atol=1e-6,
    )


@pytest.mark.parametrize(
    "stretch_node_definition",
    [
        linear_stretch.LINEAR_STRETCH_NODE_DEFINITION,
        asinh_stretch.ASINH_STRETCH_NODE_DEFINITION,
        gamma_stretch.GAMMA_STRETCH_NODE_DEFINITION,
        log_stretch.LOG_STRETCH_NODE_DEFINITION,
        auto_stretch.AUTO_STRETCH_NODE_DEFINITION,
    ],
    ids=lambda stretch_node_definition: stretch_node_definition.node_type_identifier,
)
def test_execute_rejects_bayer_mosaic(run_image_filter, stretch_node_definition):
    """Reject every stretch node input that still carries a Bayer pattern.

    Args:
        run_image_filter: Execute a single-input backend in memory.
        stretch_node_definition: Stretch node expected to reject the mosaic.
    """
    with pytest.raises(ValueError, match="Bayer"):
        run_image_filter(
            stretch_node_definition,
            numpy.array([0.25, 2.0], dtype=numpy.float32),
            stored_bayer_pattern="RGGB",
        )


def test_auto_execute_writes_the_processed_image(run_image_filter):
    """Publish automatic stretch output equal to the direct image transform."""
    source_image_pixels = numpy.array(
        [[-2.0, 0.0, numpy.nan, 8.0, 2.0]], dtype=numpy.float32
    )
    actual_result_pixels = run_image_filter(auto_stretch.AUTO_STRETCH_NODE_DEFINITION, source_image_pixels)
    numpy.testing.assert_array_equal(
        actual_result_pixels,
        auto_stretch.stretch_auto_image(source_image_pixels),
    )
