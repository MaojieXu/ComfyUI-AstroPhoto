"""Expose the existing directory without copying its members."""

from ..workflow import Input, NodeDefinition, Output

source = Input("source", "ASTRO_FOLDER_SOURCE", display_name="Folder")
folder = Output("folder_path", "FOLDER_PATH", preview=True, members="source", display_name="Folder path",
                description="Path of the selected folder.")
NODE = NodeDefinition(
    node_id="AstroPhotoFolderSource", category="AstroPhoto/Common Nodes", display_name="Import Folder",
    description="Read a local folder or a registered collection. Browsing never changes its members.",
    translations={"zh-CN": {"outputs.folder_path.description": "所选目录的路径。",
                            "title": "导入文件夹", "source": "文件夹", "folder_path": "目录路径",
                            "description": "读取本地文件夹或素材库集合，浏览单帧不改变输出范围。"}},
    inputs=(source,), outputs=(folder,), backend=lambda ctx: ctx[source],
)
