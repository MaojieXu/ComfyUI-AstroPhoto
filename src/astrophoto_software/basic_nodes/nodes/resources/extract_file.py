"""Declare the resource node that selects a single sequence member."""

from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Output, Parameter, Preview, load_i18n

node_locale_catalog = load_i18n(__file__)

file_path = Output.image("file_path", label=node_locale_catalog.outputs.file_path)
folder = Input[tuple[Path, ...]]("folder_path", "folder", node_locale_catalog.inputs.folder_path)

NODE = NodeDefinition(
    "AstroPhotoExtractFile",
    node_locale_catalog.title,
    (file_path,),
    None,
    node_locale_catalog.description,
    inputs=(folder,),
    parameters=(
        Parameter(
            "selection",
            node_locale_catalog.parameters.selection.label,
            "",
            relative_to=folder,
            resource="member",
            summary=node_locale_catalog.parameters.selection.summary,
            description=node_locale_catalog.parameters.selection.description,
        ),
    ),
    components=(Preview(file_path),),
    resource="extract",
)
