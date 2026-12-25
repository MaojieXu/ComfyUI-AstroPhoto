"""Limit pixel values to a minimum and maximum."""

import numpy

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    NumberFieldControlComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
CLIPPED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)
MINIMUM_CLIP_VALUE_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "minimum",
    localized_help_record=node_locale_catalog.parameters.minimum,
    default_parameter_value=0.0,
    parameter_step_increment=0.01,
)
MAXIMUM_CLIP_VALUE_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "maximum",
    localized_help_record=node_locale_catalog.parameters.maximum,
    default_parameter_value=1.0,
    parameter_step_increment=0.01,
)


def change_image_sample_range(
    source_image_pixels: Float32ImageArray,
    minimum_sample_value: float = 0.0,
    maximum_sample_value: float = 1.0,
) -> Float32ImageArray:
    """Limit every image sample to an inclusive value range.

    Args:
        source_image_pixels: Float32 image samples to limit.
        minimum_sample_value: Smallest value retained in the result.
        maximum_sample_value: Largest value retained in the result.

    Returns:
        Float32 image samples clipped to the requested inclusive range.

    Raises:
        ValueError: The minimum value is greater than the maximum value.
    """
    if minimum_sample_value > maximum_sample_value:
        raise ValueError(
            f"Clip minimum {minimum_sample_value} must not exceed maximum {maximum_sample_value}"
        )
    return numpy.asarray(
        numpy.clip(source_image_pixels, minimum_sample_value, maximum_sample_value),
        dtype=numpy.float32,
    )


def run_clip_node(node_execution_context: NodeExecutionContext) -> None:
    """Run sample clipping and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    clipped_image_pixels = change_image_sample_range(
        source_image_pixels,
        node_execution_context[MINIMUM_CLIP_VALUE_PARAMETER],
        node_execution_context[MAXIMUM_CLIP_VALUE_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        clipped_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(CLIPPED_IMAGE_OUTPUT),
    )


CLIP_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    CLIPPED_IMAGE_OUTPUT,
    default_preview_port=CLIPPED_IMAGE_OUTPUT,
)


CLIP_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoClip",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(CLIPPED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(MINIMUM_CLIP_VALUE_PARAMETER, MAXIMUM_CLIP_VALUE_PARAMETER),
    declared_component_descriptors=(
        NumberFieldControlComponent(MINIMUM_CLIP_VALUE_PARAMETER),
        NumberFieldControlComponent(MAXIMUM_CLIP_VALUE_PARAMETER),
        CLIP_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_clip_node,
)
