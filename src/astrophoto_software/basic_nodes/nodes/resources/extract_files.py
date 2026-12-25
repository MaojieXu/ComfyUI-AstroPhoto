"""Declare the resource node that extracts several sequence members."""

from pathlib import Path

from astrophoto.nodes import (
    HostNodeDefinition,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    load_localized_node_catalog,
)

node_locale_catalog = load_localized_node_catalog(__file__)

SELECTED_FOLDER_OUTPUT = NodeOutputPort(
    "folder_path", node_locale_catalog.outputs.folder_path, "folder"
)
SEQUENCE_FOLDER_INPUT = NodeInputPort[tuple[Path, ...]](
    "folder_path", "folder", node_locale_catalog.inputs.folder_path
)

EXTRACT_FILES_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoExtractFiles",
    node_locale_catalog.title,
    (SELECTED_FOLDER_OUTPUT,),
    None,
    node_locale_catalog.description,
    declared_input_ports=(SEQUENCE_FOLDER_INPUT,),
    declared_parameter_descriptors=(
        NodeParameterDescriptor(
            "selection",
            node_locale_catalog.parameters.selection.label,
            "[]",
            relative_input_port=SEQUENCE_FOLDER_INPUT,
            resource_control_kind="members",
            parameter_summary_text=node_locale_catalog.parameters.selection.summary,
            parameter_description_text=node_locale_catalog.parameters.selection.description,
        ),
    ),
    declared_component_descriptors=(
        NodePreviewComponent(
            SEQUENCE_FOLDER_INPUT,
            SELECTED_FOLDER_OUTPUT,
            default_preview_port=SELECTED_FOLDER_OUTPUT,
        ),
    ),
    resource_action_kind="select",
    is_terminal_node=True,
)
