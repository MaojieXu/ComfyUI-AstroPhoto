"""Resolve a local or library file for use on the canvas."""

from astrophoto.nodes import HostNodeDefinition, NodeOutputPort, NodePreviewComponent, load_localized_node_catalog

from . import create_resource_parameter

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_FILE_OUTPUT = NodeOutputPort.create_image_output(
    "file_path", port_display_label=node_locale_catalog.outputs.file_path
)

FILE_SOURCE_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoFileSource",
    node_locale_catalog.title,
    (SOURCE_FILE_OUTPUT,),
    None,
    node_locale_catalog.description,
    declared_parameter_descriptors=(
        create_resource_parameter("source", node_locale_catalog.parameters.source, resource_control_kind="file-source"),
    ),
    declared_component_descriptors=(NodePreviewComponent(SOURCE_FILE_OUTPUT),),
    resource_action_kind="file",
)
