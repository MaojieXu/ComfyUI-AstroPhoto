"""Adjust HSV saturation of an RGB image."""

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

from ...environment import load_non_mosaic_image
from .hsv import change_hsv_color_samples

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
SATURATION_ADJUSTED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

SATURATION_SCALE_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "saturation",
    localized_help_record=node_locale_catalog.parameters.saturation,
    default_parameter_value=1.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=3.0,
    parameter_step_increment=0.05,
)


def run_saturation_node(node_execution_context: NodeExecutionContext) -> None:
    """Run saturation adjustment and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = load_non_mosaic_image(node_execution_context, SOURCE_IMAGE_INPUT)
    saturation_adjusted_image = change_hsv_color_samples(
        source_image_pixels,
        saturation_scale_factor=node_execution_context[SATURATION_SCALE_FACTOR_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        saturation_adjusted_image,
        source_fits_header,
        node_execution_context.get_output_path(SATURATION_ADJUSTED_IMAGE_OUTPUT),
    )


SATURATION_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    SATURATION_ADJUSTED_IMAGE_OUTPUT,
    default_preview_port=SATURATION_ADJUSTED_IMAGE_OUTPUT,
)


SATURATION_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSaturationV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(SATURATION_ADJUSTED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(SATURATION_SCALE_FACTOR_PARAMETER,),
    declared_component_descriptors=(
        SliderControlComponent(SATURATION_SCALE_FACTOR_PARAMETER),
        SATURATION_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_saturation_node,
)
