"""Declare the resource node that selects a single sequence member."""

from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Output, Parameter, Preview, Text

file_path = Output.image("file_path", label=Text("Selected file", "文件路径"))
folder = Input[tuple[Path, ...]]("folder_path", "folder", Text("Input folder", "输入目录"))

NODE = NodeDefinition(
    "AstroPhotoExtractFile",
    Text("Extract File", "提取单图"),
    (file_path,),
    None,
    Text("Reference one selected file from the input folder.", "引用输入目录中所选的一张图。"),
    inputs=(folder,),
    parameters=(Parameter("selection", Text("Select file", "选择文件"), "", relative_to=folder, resource="member"),),
    components=(Preview(file_path),),
    resource="extract",
)
