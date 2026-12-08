"""Resolve a folder source into a path for downstream nodes."""

from ....astrophoto.workflow.execution.inputs import resolve_folder
from ....astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output
from ....astrophoto.workflow.preview.definition import Preview


def _execute(node, source):
    return str(resolve_folder(node.storage(), source))


FOLDER_SOURCE = NodeDefinition(
    node_id="AstroPhotoFolderSource", category="AstroPhoto/Common Nodes",
    display_name=LocalizedText("Import Folder", "导入文件夹"),
    description=LocalizedText("Provide the absolute path of a local folder or a registered subframe group.",
                              "从本地文件夹或已登记子帧组取得绝对路径。"),
    inputs=(Input("source", "ASTRO_FOLDER_SOURCE", display_name=LocalizedText("Folder", "文件夹")),),
    outputs=(Output("folder_path", "FOLDER_PATH", display_name=LocalizedText("Source · Folder path", "来源 · 文件夹路径"),
                    tooltip=LocalizedText("Path of the selected folder.", "所选文件夹的路径。")),),
    preview=Preview.files("source", port="folder_path"),
    backend=_execute, with_node_context=True,
)
