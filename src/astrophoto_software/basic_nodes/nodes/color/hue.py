"""Rotate HSV hue of an RGB image."""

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

from ...environment import (
    Float32ImageArray,
    validate_debayered_header,
)
from .hsv import change_hsv_color_samples

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
HUE_ADJUSTED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

HUE_ROTATION_DEGREES_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "hue",
    localized_help_record=node_locale_catalog.parameters.hue,
    default_parameter_value=0.0,
    minimum_allowed_value=-180.0,
    maximum_allowed_value=180.0,
    parameter_step_increment=1.0,
)


def rotate_hsv_hue(
    source_image_pixels: Float32ImageArray,
    hue_rotation_degrees: float = 0.0,
) -> Float32ImageArray:
    """Rotate RGB hue by the requested number of degrees.

    Args:
        source_image_pixels: Float32 RGB image samples with normalized channels.
        hue_rotation_degrees: Hue rotation in degrees applied to every valid pixel.

    Returns:
        Float32 RGB image samples with rotated hue.
    """
    return change_hsv_color_samples(
        source_image_pixels, hue_rotation_degrees=hue_rotation_degrees
    )


def run_hue_node(node_execution_context: NodeExecutionContext) -> None:
    """Run hue rotation and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    hue_adjusted_image = rotate_hsv_hue(
        source_image_pixels,
        node_execution_context[HUE_ROTATION_DEGREES_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        hue_adjusted_image,
        source_fits_header,
        node_execution_context.get_output_path(HUE_ADJUSTED_IMAGE_OUTPUT),
    )


HUE_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    HUE_ADJUSTED_IMAGE_OUTPUT,
    default_preview_port=HUE_ADJUSTED_IMAGE_OUTPUT,
)


HUE_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoHue",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(HUE_ADJUSTED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(HUE_ROTATION_DEGREES_PARAMETER,),
    declared_component_descriptors=(
        SliderControlComponent(HUE_ROTATION_DEGREES_PARAMETER),
        HUE_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_hue_node,
)
