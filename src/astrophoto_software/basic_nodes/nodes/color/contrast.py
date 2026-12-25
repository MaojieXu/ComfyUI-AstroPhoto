"""Adjust contrast around an absolute pivot value."""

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
    SliderControlComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray, validate_debayered_header

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
CONTRAST_ADJUSTED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

DEFAULT_CONTRAST_FACTOR = 1.0
MINIMUM_CONTRAST_FACTOR = 0.0
MAXIMUM_CONTRAST_FACTOR = 3.0
CONTRAST_FACTOR_STEP = 0.05
DEFAULT_PIVOT_LEVEL = 0.5
PIVOT_LEVEL_STEP = 0.01
CONTRAST_FACTOR_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "contrast",
    localized_help_record=node_locale_catalog.parameters.contrast,
    default_parameter_value=DEFAULT_CONTRAST_FACTOR,
    minimum_allowed_value=MINIMUM_CONTRAST_FACTOR,
    maximum_allowed_value=MAXIMUM_CONTRAST_FACTOR,
    parameter_step_increment=CONTRAST_FACTOR_STEP,
)
PIVOT_LEVEL_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "pivot",
    localized_help_record=node_locale_catalog.parameters.pivot,
    default_parameter_value=DEFAULT_PIVOT_LEVEL,
    parameter_step_increment=PIVOT_LEVEL_STEP,
)


def change_image_contrast(
    source_image_pixels: Float32ImageArray,
    contrast_scale_factor: float = DEFAULT_CONTRAST_FACTOR,
    pivot_reference_level: float = DEFAULT_PIVOT_LEVEL,
) -> Float32ImageArray:
    """Scale image values around an absolute pivot without clipping.

    Args:
        source_image_pixels: Float32 image samples to adjust.
        contrast_scale_factor: Multiplier applied to offsets from the pivot.
        pivot_reference_level: Absolute sample level that remains unchanged.

    Returns:
        Contrast-adjusted image samples as a float32 array.
    """
    return numpy.asarray(
        (source_image_pixels - pivot_reference_level) * contrast_scale_factor
        + pivot_reference_level,
        dtype=numpy.float32,
    )


def run_contrast_node(node_execution_context: NodeExecutionContext) -> None:
    """Execute contrast adjustment and publish the generated result image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.

    Raises:
        ValueError: The source header still identifies an undebayered Bayer mosaic.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    contrast_adjusted_image = change_image_contrast(
        source_image_pixels,
        node_execution_context[CONTRAST_FACTOR_PARAMETER],
        node_execution_context[PIVOT_LEVEL_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        contrast_adjusted_image,
        source_fits_header,
        node_execution_context.get_output_path(CONTRAST_ADJUSTED_IMAGE_OUTPUT),
    )


CONTRAST_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoContrastV2",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(CONTRAST_ADJUSTED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(CONTRAST_FACTOR_PARAMETER, PIVOT_LEVEL_PARAMETER),
    declared_component_descriptors=(
        SliderControlComponent(CONTRAST_FACTOR_PARAMETER),
        NumberFieldControlComponent(PIVOT_LEVEL_PARAMETER),
        NodePreviewComponent(
            SOURCE_IMAGE_INPUT,
            CONTRAST_ADJUSTED_IMAGE_OUTPUT,
            default_preview_port=CONTRAST_ADJUSTED_IMAGE_OUTPUT,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_contrast_node,
)
