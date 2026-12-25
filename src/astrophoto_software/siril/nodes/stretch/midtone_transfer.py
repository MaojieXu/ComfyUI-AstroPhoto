"""Apply Siril's midtones transfer function to FITS images."""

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

from ...adapter.arguments import validate_ranged_number

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
MIDTONE_TRANSFERRED_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result",
    port_display_label=node_locale_catalog.outputs.result,
    declared_display_range=(0.0, 1.0),
)

MIDTONE_LOW_LEVEL_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "low",
    localized_help_record=node_locale_catalog.parameters.low,
    default_parameter_value=0.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=1.0,
    parameter_step_increment=0.001,
)
MIDTONE_CENTER_LEVEL_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "mid",
    localized_help_record=node_locale_catalog.parameters.mid,
    default_parameter_value=0.5,
    minimum_allowed_value=0.001,
    maximum_allowed_value=0.999,
    parameter_step_increment=0.001,
)
MIDTONE_HIGH_LEVEL_PARAMETER = NodeParameterDescriptor.create_float_parameter(
    "high",
    localized_help_record=node_locale_catalog.parameters.high,
    default_parameter_value=1.0,
    minimum_allowed_value=0.0,
    maximum_allowed_value=1.0,
    parameter_step_increment=0.001,
)


def build_midtone_transfer_operation_tokens(
    low_level_value: float,
    mid_level_value: float,
    high_level_value: float,
) -> tuple[str, ...]:
    """Build validated Siril command tokens for a midtone transfer.

    Args:
        low_level_value: Normalized low intensity level.
        mid_level_value: Normalized center intensity level.
        high_level_value: Normalized high intensity level.

    Returns:
        Siril mtf command name and validated level tokens.

    Raises:
        ValueError: The low level is not below the high level.
    """
    validated_low_level = validate_ranged_number(
        "low",
        low_level_value,
        minimum_parameter_value=0.0,
        maximum_parameter_value=1.0,
    )
    validated_mid_level = validate_ranged_number(
        "mid",
        mid_level_value,
        minimum_parameter_value=0.001,
        maximum_parameter_value=0.999,
    )
    validated_high_level = validate_ranged_number(
        "high",
        high_level_value,
        minimum_parameter_value=0.0,
        maximum_parameter_value=1.0,
    )
    if validated_low_level >= validated_high_level:
        raise ValueError("low must be less than high")
    return (
        "mtf",
        repr(validated_low_level),
        repr(validated_mid_level),
        repr(validated_high_level),
    )


def run_midtone_transfer_node(node_execution_context: NodeExecutionContext) -> None:
    """Run the Siril midtone transfer node and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    siril_operation_tokens = build_midtone_transfer_operation_tokens(
        node_execution_context[MIDTONE_LOW_LEVEL_PARAMETER],
        node_execution_context[MIDTONE_CENTER_LEVEL_PARAMETER],
        node_execution_context[MIDTONE_HIGH_LEVEL_PARAMETER],
    )
    node_execution_context.software_environment_context.run_image_operation(
        node_execution_context[SOURCE_IMAGE_INPUT],
        node_execution_context.get_output_path(MIDTONE_TRANSFERRED_IMAGE_OUTPUT),
        siril_operation_tokens=siril_operation_tokens,
        operation_cancellation_callback=node_execution_context.execution_checkpoint_callback,
    )


MIDTONE_TRANSFER_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSirilMidtoneTransfer",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(MIDTONE_TRANSFERRED_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(
        MIDTONE_LOW_LEVEL_PARAMETER,
        MIDTONE_CENTER_LEVEL_PARAMETER,
        MIDTONE_HIGH_LEVEL_PARAMETER,
    ),
    declared_component_descriptors=(
        SliderControlComponent(MIDTONE_LOW_LEVEL_PARAMETER),
        SliderControlComponent(MIDTONE_CENTER_LEVEL_PARAMETER),
        SliderControlComponent(MIDTONE_HIGH_LEVEL_PARAMETER),
        NodePreviewComponent(
            SOURCE_IMAGE_INPUT,
            MIDTONE_TRANSFERRED_IMAGE_OUTPUT,
            default_preview_port=MIDTONE_TRANSFERRED_IMAGE_OUTPUT,
            is_linear_display_enabled=True,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_midtone_transfer_node,
)
