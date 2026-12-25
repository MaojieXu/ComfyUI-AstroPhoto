"""Invert FITS image pixels with Siril."""

from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodePreviewComponent,
    load_localized_node_catalog,
)

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "image", port_display_label=node_locale_catalog.inputs.image
)
NEGATIVE_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result",
    port_display_label=node_locale_catalog.outputs.result,
    declared_display_range=(0.0, 1.0),
)


def build_negative_operation_tokens() -> tuple[str, ...]:
    """Return the fixed Siril operation token for pixel inversion.

    Returns:
        Tuple containing the Siril neg command name.
    """
    return ("neg",)


def run_negative_node(node_execution_context: NodeExecutionContext) -> None:
    """Run Siril image inversion and publish the generated result.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    node_execution_context.software_environment_context.run_image_operation(
        node_execution_context[SOURCE_IMAGE_INPUT],
        node_execution_context.get_output_path(NEGATIVE_IMAGE_OUTPUT),
        siril_operation_tokens=build_negative_operation_tokens(),
        operation_cancellation_callback=node_execution_context.execution_checkpoint_callback,
    )


NEGATIVE_NODE_PREVIEW_COMPONENT = NodePreviewComponent(
    SOURCE_IMAGE_INPUT,
    NEGATIVE_IMAGE_OUTPUT,
    default_preview_port=NEGATIVE_IMAGE_OUTPUT,
    is_linear_display_enabled=True,
)


NEGATIVE_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSirilNegative",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(NEGATIVE_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(),
    declared_component_descriptors=(NEGATIVE_NODE_PREVIEW_COMPONENT,),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_negative_node,
)
