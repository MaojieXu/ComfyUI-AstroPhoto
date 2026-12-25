"""Create a binary mask for monochrome pixels above a threshold."""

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
    ToggleControlComponent,
    load_localized_node_catalog,
)

from ...environment import Float32ImageArray

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
THRESHOLD_MASK_RESULT_OUTPUT = NodeOutputPort.create_image_output(
    "result",
    port_display_label=node_locale_catalog.outputs.result,
    declared_display_range=(0.0, 1.0),
)
THRESHOLD_LEVEL_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "threshold",
    localized_help_record=node_locale_catalog.parameters.threshold,
    default_parameter_value=0.5,
    parameter_step_increment=0.01,
)
SHOULD_INVERT_MASK_PARAMETER = NodeParameterDescriptor.create_boolean_parameter(
    "invert",
    localized_help_record=node_locale_catalog.parameters.invert,
    is_default_parameter_value=False,
)


def create_threshold_mask(
    source_image_pixels: Float32ImageArray,
    threshold_sample_level: float = 0.5,
    should_invert_mask: bool = False,
) -> Float32ImageArray:
    """Create a Float32 binary mask for monochrome samples above a threshold.

    Args:
        source_image_pixels: Float32 monochrome image samples to classify.
        threshold_sample_level: Exclusive lower boundary for selected samples.
        should_invert_mask: Whether to select samples at or below the threshold instead.

    Returns:
        Float32 mask of ones and zeros with NaNs preserved where input samples are missing.

    Raises:
        ValueError: The input is not a two-dimensional monochrome image.
    """
    float32_image_pixels = numpy.asarray(source_image_pixels, dtype=numpy.float32)
    if float32_image_pixels.ndim != 2:
        raise ValueError(
            "Threshold Mask requires a monochrome image, "
            f"received {float32_image_pixels.shape}"
        )
    is_sample_missing = numpy.isnan(float32_image_pixels)
    is_sample_selected = float32_image_pixels > threshold_sample_level
    if should_invert_mask:
        is_sample_selected = ~is_sample_selected & ~is_sample_missing
    mask_image_pixels = is_sample_selected.astype(numpy.float32)
    mask_image_pixels[is_sample_missing] = numpy.nan
    return mask_image_pixels


def run_threshold_mask_node(node_execution_context: NodeExecutionContext) -> None:
    """Run threshold masking and publish the generated mask image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    threshold_mask_pixels = create_threshold_mask(
        source_image_pixels,
        node_execution_context[THRESHOLD_LEVEL_PARAMETER],
        node_execution_context[SHOULD_INVERT_MASK_PARAMETER],
    )
    node_execution_context.software_environment_context.save_float32_result(
        threshold_mask_pixels,
        source_fits_header,
        node_execution_context.get_output_path(THRESHOLD_MASK_RESULT_OUTPUT),
    )


THRESHOLD_MASK_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    THRESHOLD_MASK_RESULT_OUTPUT,
    default_preview_port=THRESHOLD_MASK_RESULT_OUTPUT,
)


THRESHOLD_MASK_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoThresholdMask",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(THRESHOLD_MASK_RESULT_OUTPUT,),
    declared_parameter_descriptors=(THRESHOLD_LEVEL_PARAMETER, SHOULD_INVERT_MASK_PARAMETER),
    declared_component_descriptors=(
        NumberFieldControlComponent(THRESHOLD_LEVEL_PARAMETER),
        ToggleControlComponent(SHOULD_INVERT_MASK_PARAMETER),
        THRESHOLD_MASK_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_threshold_mask_node,
)
