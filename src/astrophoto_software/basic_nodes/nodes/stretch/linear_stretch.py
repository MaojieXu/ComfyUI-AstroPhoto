"""Linear Stretch for FITS images."""

from math import isfinite

import numpy
from astropy.visualization import ManualInterval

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

from ...environment import Float32ImageArray, validate_debayered_header

node_locale_catalog = load_localized_node_catalog(__file__)

LINEAR_SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
LINEAR_STRETCHED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result",
    port_display_label=node_locale_catalog.outputs.result,
    declared_display_range=(0.0, 1.0),
)

LINEAR_BLACK_LEVEL_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "black",
    localized_help_record=node_locale_catalog.parameters.black,
    default_parameter_value=0.0,
    parameter_step_increment=0.01,
)
LINEAR_WHITE_LEVEL_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "white",
    localized_help_record=node_locale_catalog.parameters.white,
    default_parameter_value=1.0,
    parameter_step_increment=0.01,
)


def stretch_linear_image(
    source_image_pixels: Float32ImageArray,
    black_level_value: float,
    white_level_value: float,
) -> Float32ImageArray:
    """Linearly map samples from a black level to a white level.

    Args:
        source_image_pixels: Float32 image samples to stretch.
        black_level_value: Input sample value mapped to zero.
        white_level_value: Input sample value mapped to one.

    Returns:
        Float32 linearly stretched image samples.

    Raises:
        ValueError: The levels are non-finite or the white level is not above black.
    """
    if not (
        isfinite(black_level_value)
        and isfinite(white_level_value)
        and white_level_value > black_level_value
    ):
        raise ValueError("Linear Stretch requires finite black and white levels with white greater than black")
    stretched_image_pixels = numpy.empty_like(
        source_image_pixels, dtype=numpy.float32
    )
    ManualInterval(black_level_value, white_level_value)(
        source_image_pixels, clip=False, out=stretched_image_pixels
    )
    return stretched_image_pixels


def run_linear_stretch_node(node_execution_context: NodeExecutionContext) -> None:
    """Run linear stretching and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[LINEAR_SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    stretched_image_pixels = stretch_linear_image(
        source_image_pixels,
        node_execution_context[LINEAR_BLACK_LEVEL_PARAMETER],
        node_execution_context[LINEAR_WHITE_LEVEL_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        stretched_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(LINEAR_STRETCHED_IMAGE_OUTPUT),
    )


LINEAR_STRETCH_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    LINEAR_SOURCE_IMAGE_INPUT,
    LINEAR_STRETCHED_IMAGE_OUTPUT,
    default_preview_port=LINEAR_STRETCHED_IMAGE_OUTPUT,
    is_linear_display_enabled=True,
)


LINEAR_STRETCH_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoLinearStretchV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(LINEAR_SOURCE_IMAGE_INPUT,),
    declared_output_ports=(LINEAR_STRETCHED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(LINEAR_BLACK_LEVEL_PARAMETER, LINEAR_WHITE_LEVEL_PARAMETER),
    declared_component_descriptors=(
        NumberFieldControlComponent(LINEAR_BLACK_LEVEL_PARAMETER),
        NumberFieldControlComponent(LINEAR_WHITE_LEVEL_PARAMETER),
        LINEAR_STRETCH_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(LINEAR_SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_linear_stretch_node,
)
