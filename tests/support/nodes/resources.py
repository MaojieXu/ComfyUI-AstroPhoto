"""Minimal independent resource declarations for host tests."""

from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Output, Parameter, Preview, Registration, SoftwareBundle, Text, register

LABEL = Text("Fixture", "Fixture")
DESCRIPTION = Text("Independent test resource.", "Independent test resource.")


def file_source(node_id: str = "TestFileSource") -> NodeDefinition:
    """Declare a library file source for framework tests."""
    output = Output.image("file_path", label=LABEL)
    return NodeDefinition(
        node_id,
        LABEL,
        (output,),
        None,
        DESCRIPTION,
        parameters=(Parameter("source", LABEL, "", resource="file-source"),),
        components=(Preview(output),),
        resource="file",
    )


def folder_source(node_id: str = "TestFolderSource") -> NodeDefinition:
    """Declare a library folder source for framework tests."""
    output = Output("folder_path", LABEL, "folder")
    return NodeDefinition(
        node_id,
        LABEL,
        (output,),
        None,
        DESCRIPTION,
        parameters=(Parameter("source", LABEL, "", resource="folder-source"),),
        components=(Preview(output),),
        resource="folder",
    )


def aggregate(node_id: str = "TestAggregate") -> NodeDefinition:
    """Declare a fixture that groups independent inputs."""
    files = Input[tuple[Path, ...]]("files", "image", LABEL, prefix="file")
    folders = Input[tuple[Path, ...]]("folders", "folder", LABEL, prefix="folder")
    output = Output("folder_path", LABEL, "folder")
    return NodeDefinition(
        node_id,
        LABEL,
        (output,),
        None,
        DESCRIPTION,
        inputs=(files, folders),
        components=(Preview(output),),
        resource="aggregate",
        terminal=True,
    )


def extract_file(node_id: str = "TestExtractFile") -> NodeDefinition:
    """Declare a single-member extraction fixture."""
    folder = Input[tuple[Path, ...]]("folder_path", "folder", LABEL)
    output = Output.image("file_path", label=LABEL)
    return NodeDefinition(
        node_id,
        LABEL,
        (output,),
        None,
        DESCRIPTION,
        inputs=(folder,),
        parameters=(Parameter("selection", LABEL, "", relative_to=folder, resource="member"),),
        components=(Preview(output),),
        resource="extract",
    )


def extract_files(node_id: str = "TestExtractFiles") -> NodeDefinition:
    """Declare a multiple-member extraction fixture."""
    folder = Input[tuple[Path, ...]]("folder_path", "folder", LABEL)
    output = Output("folder_path", LABEL, "folder")
    return NodeDefinition(
        node_id,
        LABEL,
        (output,),
        None,
        DESCRIPTION,
        inputs=(folder,),
        parameters=(Parameter("selection", LABEL, "[]", relative_to=folder, resource="members"),),
        components=(Preview(folder, output, default=output),),
        resource="select",
        terminal=True,
    )


def collect_image(node_id: str = "TestCollectImage") -> NodeDefinition:
    """Declare an image collection fixture."""
    source = Input.image("source", label=LABEL)
    return NodeDefinition(
        node_id,
        LABEL,
        (),
        None,
        DESCRIPTION,
        inputs=(source,),
        parameters=(Parameter("catalog", LABEL, "", resource="image-catalog"),),
        components=(Preview(source),),
        resource="collect_image",
        terminal=True,
    )


def collect_folder(node_id: str = "TestCollectFolder") -> NodeDefinition:
    """Declare a sequence collection fixture."""
    source = Input[tuple[Path, ...]]("source", "folder", LABEL)
    return NodeDefinition(
        node_id,
        LABEL,
        (),
        None,
        DESCRIPTION,
        inputs=(source,),
        parameters=(Parameter("catalog", LABEL, "", resource="folder-catalog"),),
        components=(Preview(source),),
        resource="collect_folder",
        terminal=True,
    )


def resource_entries(*nodes: NodeDefinition, bundle_id: str = "resource_fixture") -> dict[str, Registration]:
    """Register only the resource fixtures selected by the caller."""
    bundle = SoftwareBundle(bundle_id, LABEL, DESCRIPTION, nodes)
    return {entry.node.node_id: entry for entry in register(bundle)}
