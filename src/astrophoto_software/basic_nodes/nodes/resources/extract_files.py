"""Declare the resource node that extracts several sequence members."""

from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Output, Parameter, Preview, Text

selected_folder = Output("folder_path", Text("Selected folder", "选集目录"), "folder")
folder = Input[tuple[Path, ...]]("folder_path", "folder", Text("Input folder", "输入目录"))

NODE = NodeDefinition(
    "AstroPhotoExtractFiles",
    Text("Select Files", "筛选文件"),
    (selected_folder,),
    None,
    Text("Publish the selected files as one directory.", "将所选文件发布为一个目录。"),
    inputs=(folder,),
    parameters=(Parameter("selection", Text("Select files", "选择文件"), "[]", relative_to=folder, resource="members"),),
    components=(Preview(folder, selected_folder, default=selected_folder),),
    resource="select",
    terminal=True,
)
