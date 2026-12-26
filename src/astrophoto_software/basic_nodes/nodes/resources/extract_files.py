"""Declare the resource node that extracts several sequence members."""

from pathlib import Path

from astrophoto.nodes import (
    HostNodeDefinition,
    NodeInputPort,
    NodeOutputPort,
    NodePreviewComponent,
    load_localized_node_catalog,
)

from . import create_resource_parameter

node_locale_catalog = load_localized_node_catalog(__file__)

SELECTED_SEQUENCE_OUTPUT = NodeOutputPort(
    "folder_path", node_locale_catalog.outputs.folder_path, "folder"
)
SEQUENCE_FOLDER_INPUT = NodeInputPort[tuple[Path, ...]](
    "folder_path", "folder", node_locale_catalog.inputs.folder_path
)

EXTRACT_FILES_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoExtractFiles",
    node_locale_catalog.title,
    (SELECTED_SEQUENCE_OUTPUT,),
    None,
    node_locale_catalog.description,
    declared_input_ports=(SEQUENCE_FOLDER_INPUT,),
    declared_parameter_descriptors=(
        create_resource_parameter(
            "selection",
            node_locale_catalog.parameters.selection,
            default_parameter_value="[]",
            relative_input_port=SEQUENCE_FOLDER_INPUT,
            resource_control_kind="members",
        ),
    ),
    declared_component_descriptors=(
        NodePreviewComponent(
            SEQUENCE_FOLDER_INPUT,
            SELECTED_SEQUENCE_OUTPUT,
            default_preview_port=SELECTED_SEQUENCE_OUTPUT,
        ),
    ),
    resource_action_kind="select",
    is_terminal_node=True,
)
