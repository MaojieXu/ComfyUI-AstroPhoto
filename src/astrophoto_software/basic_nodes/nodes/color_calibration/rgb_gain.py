"""Multiply RGB channels by independent gains."""

import numpy

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    SliderControlComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray, validate_debayered_header

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
RGB_GAIN_ADJUSTED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

RED_GAIN_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "red_gain",
    localized_help_record=node_locale_catalog.parameters.red_gain,
    default_parameter_value=1.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=4.0,
    parameter_step_increment=0.01,
)
GREEN_GAIN_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "green_gain",
    localized_help_record=node_locale_catalog.parameters.green_gain,
    default_parameter_value=1.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=4.0,
    parameter_step_increment=0.01,
)
BLUE_GAIN_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "blue_gain",
    localized_help_record=node_locale_catalog.parameters.blue_gain,
    default_parameter_value=1.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=4.0,
    parameter_step_increment=0.01,
)
RGB_GAIN_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    RGB_GAIN_ADJUSTED_IMAGE_OUTPUT,
    default_preview_port=RGB_GAIN_ADJUSTED_IMAGE_OUTPUT,
)


def apply_rgb_channel_gains(
    source_image_pixels: Float32ImageArray,
    red_gain_factor: float = 1.0,
    green_gain_factor: float = 1.0,
    blue_gain_factor: float = 1.0,
) -> Float32ImageArray:
    """Multiply red, green, and blue samples by independent channel gains.

    Args:
        source_image_pixels: Float32 RGB image samples to scale.
        red_gain_factor: Multiplier applied to the red channel.
        green_gain_factor: Multiplier applied to the green channel.
        blue_gain_factor: Multiplier applied to the blue channel.

    Returns:
        Float32 RGB image samples with per-channel gain applied.

    Raises:
        ValueError: The input is not a three-channel RGB image.
    """
    if source_image_pixels.ndim != 3 or source_image_pixels.shape[0] != 3:
        raise ValueError(f"RGB Gain requires an RGB image, received {source_image_pixels.shape}")
    channel_gain_factors = numpy.asarray(
        (red_gain_factor, green_gain_factor, blue_gain_factor), dtype=numpy.float32
    )[:, None, None]
    return numpy.asarray(source_image_pixels * channel_gain_factors, dtype=numpy.float32)


def run_rgb_gain_node(node_execution_context: NodeExecutionContext) -> None:
    """Run RGB channel gain and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    gained_image_pixels = apply_rgb_channel_gains(
        source_image_pixels,
        node_execution_context[RED_GAIN_FACTOR_PARAMETER],
        node_execution_context[GREEN_GAIN_FACTOR_PARAMETER],
        node_execution_context[BLUE_GAIN_FACTOR_PARAMETER],
    )
    node_execution_context.execution_checkpoint_callback()
    node_execution_context.software_environment_context.save_float32_result(
        gained_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(RGB_GAIN_ADJUSTED_IMAGE_OUTPUT),
    )


RGB_GAIN_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoRGBGain",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(RGB_GAIN_ADJUSTED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(
        RED_GAIN_FACTOR_PARAMETER,
        GREEN_GAIN_FACTOR_PARAMETER,
        BLUE_GAIN_FACTOR_PARAMETER,
    ),
    declared_component_descriptors=(
        SliderControlComponent(RED_GAIN_FACTOR_PARAMETER),
        SliderControlComponent(GREEN_GAIN_FACTOR_PARAMETER),
        SliderControlComponent(BLUE_GAIN_FACTOR_PARAMETER),
        RGB_GAIN_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_rgb_gain_node,
)
