"""Declare the resource node that extracts several sequence members."""

from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Output, Parameter, Preview, load_i18n

node_locale_catalog = load_i18n(__file__)

selected_folder = Output("folder_path", node_locale_catalog.outputs.folder_path, "folder")
folder = Input[tuple[Path, ...]]("folder_path", "folder", node_locale_catalog.inputs.folder_path)

NODE = NodeDefinition(
    "AstroPhotoExtractFiles",
    node_locale_catalog.title,
    (selected_folder,),
    None,
    node_locale_catalog.description,
    inputs=(folder,),
    parameters=(
        Parameter(
            "selection",
            node_locale_catalog.parameters.selection.label,
            "[]",
            relative_to=folder,
            resource="members",
            summary=node_locale_catalog.parameters.selection.summary,
            description=node_locale_catalog.parameters.selection.description,
        ),
    ),
    components=(Preview(folder, selected_folder, default=selected_folder),),
    resource="select",
    terminal=True,
)
