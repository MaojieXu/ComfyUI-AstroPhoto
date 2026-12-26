"""Declare the resource node that groups files into a sequence."""

from pathlib import Path

from astrophoto.nodes import HostNodeDefinition, NodeInputPort, NodeOutputPort, NodePreviewComponent, load_localized_node_catalog

node_locale_catalog = load_localized_node_catalog(__file__)

AGGREGATED_SEQUENCE_OUTPUT = NodeOutputPort(
    "folder_path", node_locale_catalog.outputs.folder_path, "folder"
)
SOURCE_FILES_INPUT = NodeInputPort[tuple[Path, ...]](
    "files", "image", node_locale_catalog.inputs.files, dynamic_port_prefix="file"
)
SOURCE_FOLDERS_INPUT = NodeInputPort[tuple[Path, ...]](
    "folders", "folder", node_locale_catalog.inputs.folders, dynamic_port_prefix="folder"
)

AGGREGATE_RESOURCE_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoAggregate",
    node_locale_catalog.title,
    (AGGREGATED_SEQUENCE_OUTPUT,),
    None,
    node_locale_catalog.description,
    declared_input_ports=(SOURCE_FILES_INPUT, SOURCE_FOLDERS_INPUT),
    declared_component_descriptors=(NodePreviewComponent(AGGREGATED_SEQUENCE_OUTPUT),),
    resource_action_kind="aggregate",
    is_terminal_node=True,
)
