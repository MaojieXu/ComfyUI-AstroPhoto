"""Flip FITS images about the horizontal axis with Siril."""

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
MIRROR_X_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=node_locale_catalog.outputs.result
)


def build_mirror_x_operation_tokens() -> tuple[str, ...]:
    """Return the fixed Siril operation token for horizontal-axis mirroring.

    Returns:
        Tuple containing the Siril mirrorx command name.
    """
    return ("mirrorx",)


def run_mirror_x_node(node_execution_context: NodeExecutionContext) -> None:
    """Run Siril mirror-x and publish the generated image.

    Args:
        node_execution_context: Active node execution context with resolved inputs and outputs.
    """
    node_execution_context.software_environment_context.run_image_operation(
        node_execution_context[SOURCE_IMAGE_INPUT],
        node_execution_context.get_output_path(MIRROR_X_IMAGE_OUTPUT),
        siril_operation_tokens=build_mirror_x_operation_tokens(),
        operation_cancellation_callback=node_execution_context.execution_checkpoint_callback,
    )


MIRROR_X_NODE_DEFINITION = HostNodeDefinition(
    node_type_identifier="AstroPhotoSirilMirrorX",
    display_title_text=node_locale_catalog.title,
    category_label_text=node_locale_catalog.category,
    display_description_text=node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_output_ports=(MIRROR_X_IMAGE_OUTPUT,),
    declared_parameter_descriptors=(),
    declared_component_descriptors=(
        NodePreviewComponent(
            SOURCE_IMAGE_INPUT,
            MIRROR_X_IMAGE_OUTPUT,
            default_preview_port=MIRROR_X_IMAGE_OUTPUT,
        ),
    ),
    batch_execution_policy=BatchExecutionPolicy(SOURCE_IMAGE_INPUT),
    execution_backend_callback=run_mirror_x_node,
)
