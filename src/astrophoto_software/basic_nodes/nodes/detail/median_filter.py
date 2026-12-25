"""Filter FITS image detail with a spatial median kernel."""

import numpy

from astrophoto.nodes import (
    BatchExecutionPolicy,
    ChoiceSelectControl,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    load_localized_node_catalog,
)

from ...environment import (
    Float32ImageArray,
    validate_debayered_header,
    validate_finite_pixels,
)

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
MEDIAN_FILTERED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

MEDIAN_FILTER_KERNEL_SIZE_PIXELS_PARAMETER = NodeParameterDescriptor.create_choice_parameter(
    "size",
    localized_help_record=node_locale_catalog.parameters.size,
    default_parameter_value="3",
    choice_option_values=("3", "5", "7"),
)


def filter_median_image(
    source_image_pixels: Float32ImageArray,
    kernel_size_pixels: int,
) -> Float32ImageArray:
    """Filter image detail with a spatial median kernel.

    Args:
        source_image_pixels: Float32 image samples to filter.
        kernel_size_pixels: Odd median kernel width and height in pixels.

    Returns:
        Float32 image samples after spatial median filtering.
    """
    from scipy.ndimage import median_filter

    filtered_image_pixels = median_filter(
        source_image_pixels,
        size=kernel_size_pixels,
        axes=(-2, -1),
    )
    return numpy.asarray(filtered_image_pixels, dtype=numpy.float32)


def run_median_filter_node(node_execution_context: NodeExecutionContext) -> None:
    """Run median filtering and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    source_image_pixels, source_fits_header = node_execution_context.software_environment_context.load_working_image(
        node_execution_context[SOURCE_IMAGE_INPUT]
    )
    validate_debayered_header(source_fits_header)
    validate_finite_pixels(source_image_pixels)
    filtered_image_pixels = filter_median_image(
        source_image_pixels,
        int(node_execution_context[MEDIAN_FILTER_KERNEL_SIZE_PIXELS_PARAMETER]),
    )
    node_execution_context.software_environment_context.save_float32_result(
        filtered_image_pixels,
        source_fits_header,
        node_execution_context.get_output_path(MEDIAN_FILTERED_IMAGE_OUTPUT),
    )


MEDIAN_FILTER_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    MEDIAN_FILTERED_IMAGE_OUTPUT,
    default_preview_port=MEDIAN_FILTERED_IMAGE_OUTPUT,
)


MEDIAN_FILTER_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoMedianFilter",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(MEDIAN_FILTERED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(MEDIAN_FILTER_KERNEL_SIZE_PIXELS_PARAMETER,),
    declared_component_descriptors=(
        ChoiceSelectControl(MEDIAN_FILTER_KERNEL_SIZE_PIXELS_PARAMETER),
        MEDIAN_FILTER_NODE_PREVIEW_COMPONENT,
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_median_filter_node,
)
