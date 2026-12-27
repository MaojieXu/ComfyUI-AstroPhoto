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


def run_fixture_image_source(image_source_context, supplied_parameter_values):
    """Resolve a fixture selection through the source context.

    Args:
        image_source_context: Source operations bound to the test canvas.
        supplied_parameter_values: Fixture node parameter values.
    """
    return image_source_context.resolve_image_source(supplied_parameter_values["source"])


def run_fixture_sequence_source(image_source_context, supplied_parameter_values):
    """Resolve an isolated sequence selection.

    Args:
        image_source_context: Test canvas operations.
        supplied_parameter_values: Serialized selector.
    """
    return image_source_context.resolve_sequence_source(supplied_parameter_values["source"])


def run_fixture_library_save(resource_node_context, supplied_parameter_values):
    """Save an isolated fixture through the library service.

    Args:
        resource_node_context: Test canvas operations.
        supplied_parameter_values: Source and catalog settings.
    """
    return resource_node_context.save_library_asset(supplied_parameter_values["source"], supplied_parameter_values["catalog"])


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
        resource_execution_callback=run_fixture_image_source,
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
        resource_execution_callback=run_fixture_sequence_source,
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
        resource_execution_callback=run_fixture_library_save,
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
