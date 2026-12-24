"""Declare the resource node that collects a sequence into the library."""

from pathlib import Path

from astrophoto.nodes import Input, NodeDefinition, Parameter, Preview, Text

folder_source = Input[tuple[Path, ...]]("source", "folder", Text("Folder", "输入目录"))

NODE = NodeDefinition(
    "AstroPhotoCollectFolder",
    Text("Collect Folder", "目录入库"),
    (),
    None,
    Text("Import the connected folder as a sequence.", "将输入目录作为一个序列导入素材库。"),
    inputs=(folder_source,),
    parameters=(Parameter("catalog", Text("Import settings", "入库设置"), "", resource="folder-catalog"),),
    components=(Preview(folder_source),),
    resource="collect_folder",
    terminal=True,
)
