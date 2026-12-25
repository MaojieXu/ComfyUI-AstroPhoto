"""Declare the resource node that resolves a library sequence."""

from astrophoto.nodes import HostNodeDefinition, NodeOutputPort, NodeParameterDescriptor, NodePreviewComponent, load_localized_node_catalog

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
        NodeParameterDescriptor(
            "source",
            node_locale_catalog.parameters.source.label,
            "",
            resource_control_kind="folder-source",
            parameter_summary_text=node_locale_catalog.parameters.source.summary,
            parameter_description_text=node_locale_catalog.parameters.source.description,
        ),
    ),
    declared_component_descriptors=(NodePreviewComponent(SOURCE_FOLDER_OUTPUT),),
    resource_action_kind="folder",
)
