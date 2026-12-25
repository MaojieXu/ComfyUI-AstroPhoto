"""Declare the resource node that collects a sequence into the library."""

from pathlib import Path

from astrophoto.nodes import HostNodeDefinition, NodeInputPort, NodeParameterDescriptor, NodePreviewComponent, load_localized_node_catalog

node_locale_catalog = load_localized_node_catalog(__file__)

SOURCE_FOLDER_INPUT = NodeInputPort[tuple[Path, ...]](
    "source", "folder", node_locale_catalog.inputs.source
)

COLLECT_FOLDER_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoCollectFolder",
    node_locale_catalog.title,
    (),
    None,
    node_locale_catalog.description,
    declared_input_ports=(SOURCE_FOLDER_INPUT,),
    declared_parameter_descriptors=(
        NodeParameterDescriptor(
            "catalog",
            node_locale_catalog.parameters.catalog.label,
            "",
            resource_control_kind="folder-catalog",
            parameter_summary_text=node_locale_catalog.parameters.catalog.summary,
            parameter_description_text=node_locale_catalog.parameters.catalog.description,
        ),
    ),
    declared_component_descriptors=(NodePreviewComponent(SOURCE_FOLDER_INPUT),),
    resource_action_kind="collect_folder",
    is_terminal_node=True,
)
