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

from ...environment import Float32ImageArray, has_rgb_planes, load_non_mosaic_image

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
RGB_GAIN_ADJUSTED_IMAGE_OUTPUT = NodeOutputPort.create_image_output("result", port_display_label=node_locale_catalog.outputs.result)

_DEFAULT_CHANNEL_GAIN = 1.0
_MINIMUM_CHANNEL_GAIN = 0.0
_MAXIMUM_CHANNEL_GAIN = 4.0
_CHANNEL_GAIN_STEP = 0.01

RED_GAIN_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "red_gain",
    localized_help_record=node_locale_catalog.parameters.red_gain,
    default_parameter_value=_DEFAULT_CHANNEL_GAIN,
    minimum_allowed_value=_MINIMUM_CHANNEL_GAIN,
    maximum_allowed_value=_MAXIMUM_CHANNEL_GAIN,
    parameter_step_increment=_CHANNEL_GAIN_STEP,
)
GREEN_GAIN_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "green_gain",
    localized_help_record=node_locale_catalog.parameters.green_gain,
    default_parameter_value=_DEFAULT_CHANNEL_GAIN,
    minimum_allowed_value=_MINIMUM_CHANNEL_GAIN,
    maximum_allowed_value=_MAXIMUM_CHANNEL_GAIN,
    parameter_step_increment=_CHANNEL_GAIN_STEP,
)
BLUE_GAIN_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "blue_gain",
    localized_help_record=node_locale_catalog.parameters.blue_gain,
    default_parameter_value=_DEFAULT_CHANNEL_GAIN,
    minimum_allowed_value=_MINIMUM_CHANNEL_GAIN,
    maximum_allowed_value=_MAXIMUM_CHANNEL_GAIN,
    parameter_step_increment=_CHANNEL_GAIN_STEP,
)
RGB_GAIN_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    RGB_GAIN_ADJUSTED_IMAGE_OUTPUT,
    default_preview_port=RGB_GAIN_ADJUSTED_IMAGE_OUTPUT,
)


def apply_rgb_channel_gains(
    source_image_pixels: Float32ImageArray,
    red_gain_factor: float = _DEFAULT_CHANNEL_GAIN,
    green_gain_factor: float = _DEFAULT_CHANNEL_GAIN,
    blue_gain_factor: float = _DEFAULT_CHANNEL_GAIN,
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
    if not has_rgb_planes(source_image_pixels):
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
    source_image_pixels, source_fits_header = load_non_mosaic_image(node_execution_context, SOURCE_IMAGE_INPUT)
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
