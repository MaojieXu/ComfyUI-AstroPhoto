"""Minimal independent resource declarations for host tests."""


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
FIXTURE_IMAGE_COLLECTION_INPUT = NodeInputPort.create_image_input(
    "source",
    port_display_label=FIXTURE_NODE_LABEL,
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


def build_library_save_node(
    node_type_identifier: str = "TestSaveToLibrary",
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
        resource_action_kind="collect",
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
