"""Resolve a file source into a path for downstream nodes."""

from ....astrophoto.workflow.execution.inputs import resolve_file
from ....astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output
from ....astrophoto.workflow.preview.definition import Preview


def _execute(node, source):
    return str(resolve_file(node.storage(), source))


FILE_SOURCE = NodeDefinition(
    node_id="AstroPhotoFileSource", category="AstroPhoto/Common Nodes",
    display_name=LocalizedText("Import File", "导入文件"),
    description=LocalizedText("Provide a host file path from a local file or a registered asset.",
                              "从本地文件或已登记素材取得文件路径。"),
    inputs=(Input("source", "ASTRO_FILE_SOURCE", display_name=LocalizedText("File", "文件")),),
    outputs=(Output("file_path", "IMAGE_PATH", display_name=LocalizedText("Source · File path", "来源 · 文件路径"),
                    tooltip=LocalizedText("Path of the selected file.", "所选文件的路径。")),),
    preview=Preview.files("source", port="file_path", cache_input="source"),
    backend=_execute, with_node_context=True,
)
