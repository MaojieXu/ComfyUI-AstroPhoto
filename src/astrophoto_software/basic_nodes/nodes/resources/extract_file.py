"""Declare the resource node that selects a single sequence member."""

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

SELECTED_SEQUENCE_FILE_OUTPUT = NodeOutputPort.create_image_output(
    "file_path", port_display_label=node_locale_catalog.outputs.file_path
)
SEQUENCE_FOLDER_INPUT = NodeInputPort[tuple[Path, ...]](
    "folder_path", "folder", node_locale_catalog.inputs.folder_path
)

EXTRACT_FILE_NODE_DEFINITION = HostNodeDefinition(
    "AstroPhotoExtractFile",
    node_locale_catalog.title,
    (SELECTED_SEQUENCE_FILE_OUTPUT,),
    None,
    node_locale_catalog.description,
    declared_input_ports=(SEQUENCE_FOLDER_INPUT,),
    declared_parameter_descriptors=(
        NodeParameterDescriptor(
            "selection",
            node_locale_catalog.parameters.selection.label,
            "",
            relative_input_port=SEQUENCE_FOLDER_INPUT,
            resource_control_kind="member",
            parameter_summary_text=node_locale_catalog.parameters.selection.summary,
            parameter_description_text=node_locale_catalog.parameters.selection.description,
        ),
    ),
    declared_component_descriptors=(NodePreviewComponent(SELECTED_SEQUENCE_FILE_OUTPUT),),
    resource_action_kind="extract",
)
