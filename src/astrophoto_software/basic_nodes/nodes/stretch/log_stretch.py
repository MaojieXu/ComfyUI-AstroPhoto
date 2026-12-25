"""Log Stretch for FITS images."""

from math import isfinite

import numpy
from astropy.visualization import LogStretch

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

LOG_SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
LOG_STRETCHED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result",
    port_display_label=node_locale_catalog.outputs.result,
    declared_display_range=(0.0, 1.0),
)

LOG_STRETCH_STRENGTH_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "strength",
    localized_help_record=node_locale_catalog.parameters.strength,
    default_parameter_value=100.0,
    minimum_allowed_value=0.1,
    maximum_allowed_value=100.0,
    parameter_step_increment=0.1,
)


def stretch_log_image(
    source_image_pixels: Float32ImageArray,
    log_stretch_strength: float,
) -> Float32ImageArray:
    """Apply a logarithmic stretch to image samples.

    Args:
        source_image_pixels: Float32 image samples to stretch.
        log_stretch_strength: Positive logarithmic stretch strength.

    Returns:
        Float32 stretched image samples.

    Raises:
        ValueError: The strength is invalid or a sample falls outside the log domain.
    """
    if not isfinite(log_stretch_strength) or log_stretch_strength <= 0.0:
        raise ValueError("Log Stretch requires a finite positive strength")
    if numpy.any(source_image_pixels <= -1.0 / log_stretch_strength):
        raise ValueError("Log Stretch domain requires pixels greater than -1 / strength")
    stretched_image_pixels = numpy.empty_like(
        source_image_pixels, dtype=numpy.float32
    )
    LogStretch(a=log_stretch_strength)(
        source_image_pixels, clip=False, out=stretched_image_pixels
    )
    return stretched_image_pixels


def run_log_stretch_node(node_execution_context: NodeExecutionContext) -> None:
    """Run logarithmic stretching and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[LOG_SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    stretched_image_pixels = stretch_log_image(
        source_image_pixels,
        node_execution_context[LOG_STRETCH_STRENGTH_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        stretched_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(LOG_STRETCHED_IMAGE_OUTPUT),
    )


LOG_STRETCH_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    LOG_SOURCE_IMAGE_INPUT,
    LOG_STRETCHED_IMAGE_OUTPUT,
    default_preview_port=LOG_STRETCHED_IMAGE_OUTPUT,
    is_linear_display_enabled=True,
)


LOG_STRETCH_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoLogStretchV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(LOG_SOURCE_IMAGE_INPUT,),
    declared_output_ports=(LOG_STRETCHED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(LOG_STRETCH_STRENGTH_PARAMETER,),
    declared_component_descriptors=(
        SliderControlComponent(LOG_STRETCH_STRENGTH_PARAMETER),
        LOG_STRETCH_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(LOG_SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_log_stretch_node,
)
