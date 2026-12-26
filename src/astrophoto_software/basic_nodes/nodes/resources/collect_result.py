"""Declare the resource node that collects an image result."""

from astrophoto.nodes import HostNodeDefinition, NodeInputPort, NodePreviewComponent, load_localized_node_catalog

from . import create_resource_parameter

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_IMAGE_INPUT = NodeInputPort.create_image_input(
    "source", port_display_label=node_locale_catalog.inputs.source
)

COLLECT_RESULT_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoCollectResult",
    node_locale_catalog.title,
    (),
    None,
    node_locale_catalog.description,
    declared_input_ports=(SOURCE_IMAGE_INPUT,),
    declared_parameter_descriptors=(
        create_resource_parameter("catalog", node_locale_catalog.parameters.catalog, resource_control_kind="image-catalog"),
    ),
    declared_component_descriptors=(NodePreviewComponent(SOURCE_IMAGE_INPUT),),
    resource_action_kind="collect_image",
    is_terminal_node=True,
)
