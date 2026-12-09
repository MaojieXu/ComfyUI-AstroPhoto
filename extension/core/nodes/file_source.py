"""Resolve a file source into a path for downstream nodes."""

from .._dependencies import Input, Inspector, LocalizedText, NodeDefinition, Output, Preview, resolve_file


def _execute(node, source):
    return str(resolve_file(node.storage(), source))


FILE_SOURCE = NodeDefinition(
    node_id="AstroPhotoFileSource", category="AstroPhoto/Common Nodes",
    display_name=LocalizedText("Import File", "导入文件"),
    description=LocalizedText("Provide a host file path from a local file or a registered asset.",
                              "选择本地文件或已登记的素材，向下游提供文件路径。"),
    inputs=(Input("source", "ASTRO_FILE_SOURCE", display_name=LocalizedText("File", "文件")),),
    outputs=(Output("file_path", "IMAGE_PATH", display_name=LocalizedText("Source · File path", "来源 · 文件路径"),
                    tooltip=LocalizedText("Path of the selected file.", "所选文件的路径。")),),
    preview=Preview.files("source", port="file_path", cache_input="source",
                          inspector=Inspector(analysis=("source", "size", "channels", "bitpix", "stretch"),
                      parameters=("stretch_mode", "linked", "factor"))),
    backend=_execute, with_node_context=True,
)
