"""Expose a local or registered source path without creating an owned copy."""

from ..workflow import Input, NodeDefinition, Output

source = Input("source", "ASTRO_FILE_SOURCE", display_name="File")
file_path = Output("file_path", "IMAGE_PATH", preview=True, members="source", display_name="Source · File path",
                   description="Path of the selected file.")

NODE = NodeDefinition(
    node_id="AstroPhotoFileSource",
    category="AstroPhoto/Common Nodes",
    display_name="Import File",
    description="Provide a host file path from a local file or a registered asset.",
    translations={"zh-CN": {
        "title": "导入文件",
        "description": "选择本地文件或已登记的素材，向下游提供文件路径。",
        "source": "文件",
        "file_path": "来源 · 文件路径",
        "file_path.description": "所选文件的路径。",
    }},
    inputs=(source,),
    outputs=(file_path,),
    backend=lambda ctx: ctx[source],
)
