"""Minimal independent resource declarations for host tests."""

from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Output, Parameter, Preview, Registration, SoftwareBundle, Text, register

FIXTURE_NODE_LABEL = Text("Fixture", "Fixture")
FIXTURE_NODE_DESCRIPTION = Text(
    "Independent test resource.",
    "Independent test resource.",
)


def build_file_source_node(
    node_type_identifier: str = "TestFileSource",
) -> NodeDefinition:
    """Declare a library file source for framework tests.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    FIXTURE_FILE_SOURCE_OUTPUT = Output.image(
        "file_path",
        label=FIXTURE_NODE_LABEL,
    )
    return NodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (FIXTURE_FILE_SOURCE_OUTPUT,),
        None,
        FIXTURE_NODE_DESCRIPTION,
        parameters=(
            Parameter(
                "source",
                FIXTURE_NODE_LABEL,
                "",
                resource="file-source",
            ),
        ),
        components=(Preview(FIXTURE_FILE_SOURCE_OUTPUT),),
        resource="file",
    )


def build_folder_source_node(
    node_type_identifier: str = "TestFolderSource",
) -> NodeDefinition:
    """Declare a library folder source for framework tests.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    FIXTURE_FOLDER_SOURCE_OUTPUT = Output(
        "folder_path",
        FIXTURE_NODE_LABEL,
        "folder",
    )
    return NodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (FIXTURE_FOLDER_SOURCE_OUTPUT,),
        None,
        FIXTURE_NODE_DESCRIPTION,
        parameters=(
            Parameter(
                "source",
                FIXTURE_NODE_LABEL,
                "",
                resource="folder-source",
            ),
        ),
        components=(Preview(FIXTURE_FOLDER_SOURCE_OUTPUT),),
        resource="folder",
    )


def build_aggregate_resource_node(
    node_type_identifier: str = "TestAggregate",
) -> NodeDefinition:
    """Declare a fixture that groups independent inputs.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    FIXTURE_AGGREGATE_FILES_INPUT = Input[tuple[Path, ...]](
        "files",
        "image",
        FIXTURE_NODE_LABEL,
        prefix="file",
    )
    FIXTURE_AGGREGATE_FOLDERS_INPUT = Input[tuple[Path, ...]](
        "folders",
        "folder",
        FIXTURE_NODE_LABEL,
        prefix="folder",
    )
    FIXTURE_AGGREGATE_FOLDER_OUTPUT = Output(
        "folder_path",
        FIXTURE_NODE_LABEL,
        "folder",
    )
    return NodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (FIXTURE_AGGREGATE_FOLDER_OUTPUT,),
        None,
        FIXTURE_NODE_DESCRIPTION,
        inputs=(
            FIXTURE_AGGREGATE_FILES_INPUT,
            FIXTURE_AGGREGATE_FOLDERS_INPUT,
        ),
        components=(Preview(FIXTURE_AGGREGATE_FOLDER_OUTPUT),),
        resource="aggregate",
        terminal=True,
    )


def build_extract_file_node(
    node_type_identifier: str = "TestExtractFile",
) -> NodeDefinition:
    """Declare a single-member extraction fixture.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    FIXTURE_EXTRACTION_FOLDER_INPUT = Input[tuple[Path, ...]](
        "folder_path",
        "folder",
        FIXTURE_NODE_LABEL,
    )
    FIXTURE_EXTRACTION_FILE_OUTPUT = Output.image(
        "file_path",
        label=FIXTURE_NODE_LABEL,
    )
    return NodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (FIXTURE_EXTRACTION_FILE_OUTPUT,),
        None,
        FIXTURE_NODE_DESCRIPTION,
        inputs=(FIXTURE_EXTRACTION_FOLDER_INPUT,),
        parameters=(
            Parameter(
                "selection",
                FIXTURE_NODE_LABEL,
                "",
                relative_to=FIXTURE_EXTRACTION_FOLDER_INPUT,
                resource="member",
            ),
        ),
        components=(Preview(FIXTURE_EXTRACTION_FILE_OUTPUT),),
        resource="extract",
    )


def build_extract_files_node(
    node_type_identifier: str = "TestExtractFiles",
) -> NodeDefinition:
    """Declare a multiple-member extraction fixture.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    FIXTURE_EXTRACTIONS_FOLDER_INPUT = Input[tuple[Path, ...]](
        "folder_path",
        "folder",
        FIXTURE_NODE_LABEL,
    )
    FIXTURE_EXTRACTIONS_FOLDER_OUTPUT = Output(
        "folder_path",
        FIXTURE_NODE_LABEL,
        "folder",
    )
    return NodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (FIXTURE_EXTRACTIONS_FOLDER_OUTPUT,),
        None,
        FIXTURE_NODE_DESCRIPTION,
        inputs=(FIXTURE_EXTRACTIONS_FOLDER_INPUT,),
        parameters=(
            Parameter(
                "selection",
                FIXTURE_NODE_LABEL,
                "[]",
                relative_to=FIXTURE_EXTRACTIONS_FOLDER_INPUT,
                resource="members",
            ),
        ),
        components=(
            Preview(
                FIXTURE_EXTRACTIONS_FOLDER_INPUT,
                FIXTURE_EXTRACTIONS_FOLDER_OUTPUT,
                default=FIXTURE_EXTRACTIONS_FOLDER_OUTPUT,
            ),
        ),
        resource="select",
        terminal=True,
    )


def build_collect_image_node(
    node_type_identifier: str = "TestCollectImage",
) -> NodeDefinition:
    """Declare an image collection fixture.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    FIXTURE_IMAGE_COLLECTION_INPUT = Input.image(
        "source",
        label=FIXTURE_NODE_LABEL,
    )
    return NodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (),
        None,
        FIXTURE_NODE_DESCRIPTION,
        inputs=(FIXTURE_IMAGE_COLLECTION_INPUT,),
        parameters=(
            Parameter(
                "catalog",
                FIXTURE_NODE_LABEL,
                "",
                resource="image-catalog",
            ),
        ),
        components=(Preview(FIXTURE_IMAGE_COLLECTION_INPUT),),
        resource="collect_image",
        terminal=True,
    )


def build_collect_folder_node(
    node_type_identifier: str = "TestCollectFolder",
) -> NodeDefinition:
    """Declare a sequence collection fixture.

    Args:
        node_type_identifier: Stable node type identifier assigned to the fixture.
    """
    FIXTURE_FOLDER_COLLECTION_INPUT = Input[tuple[Path, ...]](
        "source",
        "folder",
        FIXTURE_NODE_LABEL,
    )
    return NodeDefinition(
        node_type_identifier,
        FIXTURE_NODE_LABEL,
        (),
        None,
        FIXTURE_NODE_DESCRIPTION,
        inputs=(FIXTURE_FOLDER_COLLECTION_INPUT,),
        parameters=(
            Parameter(
                "catalog",
                FIXTURE_NODE_LABEL,
                "",
                resource="folder-catalog",
            ),
        ),
        components=(Preview(FIXTURE_FOLDER_COLLECTION_INPUT),),
        resource="collect_folder",
        terminal=True,
    )


def register_fixture_resource_nodes(
    *fixture_node_definitions: NodeDefinition,
    fixture_bundle_identifier: str = "resource_fixture",
) -> dict[str, Registration]:
    """Register only the resource fixtures selected by the caller.

    Args:
        fixture_node_definitions: Resource node declarations selected by the caller.
        fixture_bundle_identifier: Stable identifier assigned to the fixture software bundle.
    """
    fixture_software_bundle = SoftwareBundle(
        fixture_bundle_identifier,
        FIXTURE_NODE_LABEL,
        FIXTURE_NODE_DESCRIPTION,
        fixture_node_definitions,
    )
    return {
        fixture_registration_record.node.node_id: fixture_registration_record
        for fixture_registration_record in register(fixture_software_bundle)
    }
