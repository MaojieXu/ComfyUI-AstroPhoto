"""Bin FITS images by averaging or summing square pixel blocks with Siril."""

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

from ...adapter.arguments import ensure_boolean_value, validate_ranged_integer

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
BINNED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)

BINNING_COEFFICIENT_PARAMETER = NodeParameterDescriptor.create_integer_parameter(
    "coefficient",
    localized_help_record=node_locale_catalog.parameters.coefficient,
    default_parameter_value=2,
    minimum_allowed_value=2,
)
SHOULD_SUM_BINNED_PIXELS_PARAMETER = NodeParameterDescriptor.create_boolean_parameter(
    "sum",
    localized_help_record=node_locale_catalog.parameters.sum,
    is_default_parameter_value=False,
)


def run_pixel_binning_node(node_execution_context: NodeExecutionContext) -> None:
    """Run Siril pixel binning and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    binning_coefficient_value = validate_ranged_integer(
        "coefficient",
        node_execution_context[BINNING_COEFFICIENT_PARAMETER],
        minimum_parameter_value=2,
    )
    should_sum_binned_pixels = ensure_boolean_value(
        "sum", node_execution_context[SHOULD_SUM_BINNED_PIXELS_PARAMETER]
    )
    input_image_width_pixels, input_image_height_pixels = (
        node_execution_context.input_sizes_by_port[SOURCE_IMAGE_INPUT]
    )
    if (
        input_image_width_pixels % binning_coefficient_value != 0
        or input_image_height_pixels % binning_coefficient_value != 0
    ):
        raise ValueError(
            "Image width and height must be divisible by coefficient "
            f"{binning_coefficient_value}"
        )
    siril_operation_tokens = ["binxy", str(binning_coefficient_value)]
    if should_sum_binned_pixels:
        siril_operation_tokens.append("-sum")
    node_execution_context.software_environment_context.run_image_operation(
        node_execution_context[SOURCE_IMAGE_INPUT],
        node_execution_context.get_output_path(BINNED_IMAGE_OUTPUT),
        siril_operation_tokens=tuple(siril_operation_tokens),
        operation_cancellation_callback=node_execution_context.execution_checkpoint_callback,
    )


PIXEL_BINNING_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSirilPixelBinning",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(BINNED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(
        BINNING_COEFFICIENT_PARAMETER,
        SHOULD_SUM_BINNED_PIXELS_PARAMETER,
    ),
    declared_component_descriptors=(
        NumberFieldControlComponent(BINNING_COEFFICIENT_PARAMETER),
        ToggleControlComponent(SHOULD_SUM_BINNED_PIXELS_PARAMETER),
        NodePreviewComponent(
            SOURCE_IMAGE_INPUT,
            BINNED_IMAGE_OUTPUT,
            default_preview_port=BINNED_IMAGE_OUTPUT,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_pixel_binning_node,
)
