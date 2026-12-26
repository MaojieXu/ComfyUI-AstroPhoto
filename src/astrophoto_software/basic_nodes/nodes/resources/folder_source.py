"""Resolve a local folder or library sequence for use on the canvas."""

from astrophoto.nodes import HostNodeDefinition, NodeOutputPort, NodePreviewComponent, load_localized_node_catalog

from . import create_resource_parameter

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_FOLDER_OUTPUT = NodeOutputPort(
    "folder_path", node_locale_catalog.outputs.folder_path, "folder"
)

FOLDER_SOURCE_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoFolderSource",
    node_locale_catalog.title,
    (SOURCE_FOLDER_OUTPUT,),
    None,
    node_locale_catalog.description,
    declared_parameter_descriptors=(
        create_resource_parameter("source", node_locale_catalog.parameters.source, resource_control_kind="folder-source"),
    ),
    declared_component_descriptors=(NodePreviewComponent(SOURCE_FOLDER_OUTPUT),),
    resource_action_kind="folder",
)
