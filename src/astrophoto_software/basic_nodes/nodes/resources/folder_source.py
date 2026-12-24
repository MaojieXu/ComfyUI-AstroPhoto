"""Declare the resource node that resolves a library sequence."""

from astrophoto.nodes import NodeDefinition, Output, Parameter, Preview, Text

folder_path = Output("folder_path", Text("Folder path", "目录路径"), "folder")

NODE = NodeDefinition(
    "AstroPhotoFolderSource",
    Text("Import Folder", "导入文件夹"),
    (folder_path,),
    None,
    Text("Read a local folder or a library sequence.", "读取本地文件夹或素材库序列。"),
    parameters=(Parameter("source", Text("Folder", "文件夹"), "", resource="folder-source"),),
    components=(Preview(folder_path),),
    resource="folder",
)
