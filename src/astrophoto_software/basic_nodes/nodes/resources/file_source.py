"""Declare the resource node that resolves a library file."""

from astrophoto.nodes import NodeDefinition, Output, Parameter, Preview, Text

imported_file = Output.image("file_path", label=Text("Source · File path", "来源 · 文件路径"))

NODE = NodeDefinition(
    "AstroPhotoFileSource",
    Text("Import File", "导入文件"),
    (imported_file,),
    None,
    Text("Read a local file, library image or video.", "读取本地文件、素材库单图或视频。"),
    parameters=(Parameter("source", Text("File", "文件"), "", resource="file-source"),),
    components=(Preview(imported_file),),
    resource="file",
)
