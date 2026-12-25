"""Declare the resource node that resolves a library file."""

from astrophoto.nodes import HostNodeDefinition, NodeOutputPort, NodeParameterDescriptor, NodePreviewComponent, load_localized_node_catalog

node_locale_catalog = load_localized_node_catalog(__file__)

IMPORTED_FILE_OUTPUT = NodeOutputPort.create_image_output(
    "file_path", port_display_label=node_locale_catalog.outputs.file_path
)

FILE_SOURCE_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoFileSource",
    node_locale_catalog.title,
    (IMPORTED_FILE_OUTPUT,),
    None,
    node_locale_catalog.description,
    declared_parameter_descriptors=(
        NodeParameterDescriptor(
            "source",
            node_locale_catalog.parameters.source.label,
            "",
            resource_control_kind="file-source",
            parameter_summary_text=node_locale_catalog.parameters.source.summary,
            parameter_description_text=node_locale_catalog.parameters.source.description,
        ),
    ),
    declared_component_descriptors=(NodePreviewComponent(IMPORTED_FILE_OUTPUT),),
    resource_action_kind="file",
)
