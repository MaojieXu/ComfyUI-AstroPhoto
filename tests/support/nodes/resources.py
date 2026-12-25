"""Minimal independent resource declarations for host tests."""

from pathlib import Path

from astrophoto.nodes import (
    HostNodeDefinition,
    LocalizedTextValue,
    NodeInputPort,
    NodeOutputPort,
    NodeParameterDescriptor,
    NodePreviewComponent,
    NodeRegistrationRecord,
    SoftwareBundleDefinition,
    register_software_bundles,
)

FIXTURE_NODE_LABEL = LocalizedTextValue("Fixture", "Fixture")
FIXTURE_NODE_DESCRIPTION = LocalizedTextValue(
    "Independent test resource.",
    "Independent test resource.",
)
FIXTURE_FILE_SOURCE_OUTPUT = NodeOutputPort.create_image_output(
    "file_path",
    port_display_label=FIXTURE_NODE_LABEL,
)
FIXTURE_FOLDER_SOURCE_OUTPUT = NodeOutputPort(
    "folder_path",
    FIXTURE_NODE_LABEL,
    "folder",
)
FIXTURE_AGGREGATE_FILES_INPUT: NodeInputPort[tuple[Path, ...]] = NodeInputPort(
    "files",
    "image",
    FIXTURE_NODE_LABEL,
    dynamic_port_prefix="file",
)
FIXTURE_AGGREGATE_FOLDERS_INPUT: NodeInputPort[tuple[Path, ...]] = NodeInputPort(
    "folders",
    "folder",
    FIXTURE_NODE_LABEL,
    dynamic_port_prefix="folder",
)
FIXTURE_AGGREGATE_FOLDER_OUTPUT = NodeOutputPort(
    "folder_path",
    FIXTURE_NODE_LABEL,
    "folder",
)
FIXTURE_EXTRACTION_FOLDER_INPUT: NodeInputPort[tuple[Path, ...]] = NodeInputPort(
    "folder_path",
    "folder",
    FIXTURE_NODE_LABEL,
)
FIXTURE_EXTRACTION_FILE_OUTPUT = NodeOutputPort.create_image_output(
    "file_path",
    port_display_label=FIXTURE_NODE_LABEL,
)
FIXTURE_EXTRACTIONS_FOLDER_INPUT: NodeInputPort[tuple[Path, ...]] = NodeInputPort(
    "folder_path",
    "folder",
    FIXTURE_NODE_LABEL,
)
FIXTURE_EXTRACTIONS_FOLDER_OUTPUT = NodeOutputPort(
    "folder_path",
    FIXTURE_NODE_LABEL,
    "folder",
)
FIXTURE_IMAGE_COLLECTION_INPUT = NodeInputPort.create_image_input(
    "source",
    port_display_label=FIXTURE_NODE_LABEL,
)
FIXTURE_FOLDER_COLLECTION_INPUT: NodeInputPort[tuple[Path, ...]] = NodeInputPort(
    "source",
    "folder",
    FIXTURE_NODE_LABEL,
)


def build_file_source_node(
    node_type_identifier: str = "TestFileSource",
) -> HostNodeDefinition:
    """Declare a library file source for framework tests.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    return HostNodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (FIXTURE_FILE_SOURCE_OUTPUT,),
        None,
        FIXTURE_NODE_DESCRIPTION,
        declared_parameter_descriptors=(
            NodeParameterDescriptor(
                "source",
                FIXTURE_NODE_LABEL,
                "",
                resource_control_kind="file-source",
            ),
        ),
        declared_component_descriptors=(NodePreviewComponent(FIXTURE_FILE_SOURCE_OUTPUT),),
        resource_action_kind="file",
    )


def build_folder_source_node(
    node_type_identifier: str = "TestFolderSource",
) -> HostNodeDefinition:
    """Declare a library folder source for framework tests.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    return HostNodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (FIXTURE_FOLDER_SOURCE_OUTPUT,),
        None,
        FIXTURE_NODE_DESCRIPTION,
        declared_parameter_descriptors=(
            NodeParameterDescriptor(
                "source",
                FIXTURE_NODE_LABEL,
                "",
                resource_control_kind="folder-source",
            ),
        ),
        declared_component_descriptors=(NodePreviewComponent(FIXTURE_FOLDER_SOURCE_OUTPUT),),
        resource_action_kind="folder",
    )


def build_aggregate_resource_node(
    node_type_identifier: str = "TestAggregate",
) -> HostNodeDefinition:
    """Declare a fixture that groups independent inputs.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    return HostNodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (FIXTURE_AGGREGATE_FOLDER_OUTPUT,),
        None,
        FIXTURE_NODE_DESCRIPTION,
        declared_input_ports=(
            FIXTURE_AGGREGATE_FILES_INPUT,
            FIXTURE_AGGREGATE_FOLDERS_INPUT,
        ),
        declared_component_descriptors=(NodePreviewComponent(FIXTURE_AGGREGATE_FOLDER_OUTPUT),),
        resource_action_kind="aggregate",
        is_terminal_node=True,
    )


def build_extract_file_node(
    node_type_identifier: str = "TestExtractFile",
) -> HostNodeDefinition:
    """Declare a single-member extraction fixture.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    return HostNodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (FIXTURE_EXTRACTION_FILE_OUTPUT,),
        None,
        FIXTURE_NODE_DESCRIPTION,
        declared_input_ports=(FIXTURE_EXTRACTION_FOLDER_INPUT,),
        declared_parameter_descriptors=(
            NodeParameterDescriptor(
                "selection",
                FIXTURE_NODE_LABEL,
                "",
                relative_input_port=FIXTURE_EXTRACTION_FOLDER_INPUT,
                resource_control_kind="member",
            ),
        ),
        declared_component_descriptors=(NodePreviewComponent(FIXTURE_EXTRACTION_FILE_OUTPUT),),
        resource_action_kind="extract",
    )


def build_extract_files_node(
    node_type_identifier: str = "TestExtractFiles",
) -> HostNodeDefinition:
    """Declare a multiple-member extraction fixture.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    return HostNodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (FIXTURE_EXTRACTIONS_FOLDER_OUTPUT,),
        None,
        FIXTURE_NODE_DESCRIPTION,
        declared_input_ports=(FIXTURE_EXTRACTIONS_FOLDER_INPUT,),
        declared_parameter_descriptors=(
            NodeParameterDescriptor(
                "selection",
                FIXTURE_NODE_LABEL,
                "[]",
                relative_input_port=FIXTURE_EXTRACTIONS_FOLDER_INPUT,
                resource_control_kind="members",
            ),
        ),
        declared_component_descriptors=(
            NodePreviewComponent(
                FIXTURE_EXTRACTIONS_FOLDER_INPUT,
                FIXTURE_EXTRACTIONS_FOLDER_OUTPUT,
                default_preview_port=FIXTURE_EXTRACTIONS_FOLDER_OUTPUT,
            ),
        ),
        resource_action_kind="select",
        is_terminal_node=True,
    )


def build_collect_image_node(
    node_type_identifier: str = "TestCollectImage",
) -> HostNodeDefinition:
    """Declare an image collection fixture.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    return HostNodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (),
        None,
        FIXTURE_NODE_DESCRIPTION,
        declared_input_ports=(FIXTURE_IMAGE_COLLECTION_INPUT,),
        declared_parameter_descriptors=(
            NodeParameterDescriptor(
                "catalog",
                FIXTURE_NODE_LABEL,
                "",
                resource_control_kind="image-catalog",
            ),
        ),
        declared_component_descriptors=(NodePreviewComponent(FIXTURE_IMAGE_COLLECTION_INPUT),),
        resource_action_kind="collect_image",
        is_terminal_node=True,
    )


def build_collect_folder_node(
    node_type_identifier: str = "TestCollectFolder",
) -> HostNodeDefinition:
    """Declare a sequence collection fixture.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    return HostNodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (),
        None,
        FIXTURE_NODE_DESCRIPTION,
        declared_input_ports=(FIXTURE_FOLDER_COLLECTION_INPUT,),
        declared_parameter_descriptors=(
            NodeParameterDescriptor(
                "catalog",
                FIXTURE_NODE_LABEL,
                "",
                resource_control_kind="folder-catalog",
            ),
        ),
        declared_component_descriptors=(NodePreviewComponent(FIXTURE_FOLDER_COLLECTION_INPUT),),
        resource_action_kind="collect_folder",
        is_terminal_node=True,
    )


def register_fixture_resource_nodes(
    *fixture_node_definitions: HostNodeDefinition,
    fixture_bundle_identifier: str = "resource_fixture",
) -> dict[str, NodeRegistrationRecord]:
    """Register only the resource fixtures selected by the caller.

    Args:
        fixture_node_definitions: Resource node declarations selected by the caller.
        fixture_bundle_identifier: Stable identifier assigned to the fixture software bundle.
    """
    fixture_software_bundle = SoftwareBundleDefinition(
        fixture_bundle_identifier,
        FIXTURE_NODE_LABEL,
        FIXTURE_NODE_DESCRIPTION,
        fixture_node_definitions,
    )
    return {
        fixture_registration_record.declared_node_definition.node_type_identifier: fixture_registration_record
        for fixture_registration_record in register_software_bundles(fixture_software_bundle)
    }
