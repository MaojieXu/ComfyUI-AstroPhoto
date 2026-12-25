"""Declare the resource node that groups files into a sequence."""

from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Output, Preview, load_i18n

node_locale_catalog = load_i18n(__file__)

collected_folder = Output("folder_path", node_locale_catalog.outputs.folder_path, "folder")
files = Input[tuple[Path, ...]]("files", "image", node_locale_catalog.inputs.files, prefix="file")
folders = Input[tuple[Path, ...]]("folders", "folder", node_locale_catalog.inputs.folders, prefix="folder")

NODE = NodeDefinition(
    "AstroPhotoAggregate",
    node_locale_catalog.title,
    (collected_folder,),
    None,
    node_locale_catalog.description,
    inputs=(files, folders),
    components=(Preview(collected_folder),),
    resource="aggregate",
    terminal=True,
)
