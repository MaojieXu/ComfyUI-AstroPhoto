"""Declare the resource node that groups files into a sequence."""

from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Output, Preview, Text

collected_folder = Output("folder_path", Text("Collected folder", "汇集目录"), "folder")
files = Input[tuple[Path, ...]]("files", "image", Text("Files", "文件"), prefix="file")
folders = Input[tuple[Path, ...]]("folders", "folder", Text("Folders", "目录"), prefix="folder")

NODE = NodeDefinition(
    "AstroPhotoAggregate",
    Text("Collect Files", "汇集文件"),
    (collected_folder,),
    None,
    Text("Collect files and first-level folder members.", "汇集文件和目录首层成员。"),
    inputs=(files, folders),
    components=(Preview(collected_folder),),
    resource="aggregate",
    terminal=True,
)
