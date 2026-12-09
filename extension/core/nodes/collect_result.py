"""Collect a connected file in the asset library."""

from .._dependencies import Input, Inspector, LocalizedText, NodeDefinition, Preview, import_source


def _execute(node, source, catalog):
    from comfy_api.latest import io

    operation = import_source(node.storage(), source, catalog)
    return io.NodeOutput(ui={"astrophoto_import_task": [operation]})


COLLECT_RESULT = NodeDefinition(
    node_id="AstroPhotoCollectResult", category="AstroPhoto/Common Nodes",
    display_name=LocalizedText("Collect Result", "结果入库"),
    description=LocalizedText("Import the connected file into the asset library.",
                              "将连接的文件导入素材库。"),
    inputs=(Input("source", "IMAGE_PATH",
                  display_name=LocalizedText("To import · File path", "待入库 · 文件路径"),
                  tooltip=LocalizedText("Connect a file path.", "连接文件路径。")),
            Input("catalog", "ASTRO_IMPORT_CATALOG", display_name=LocalizedText("Import settings", "入库设置"))),
    preview=Preview.files("inputs", port="source",
                          inspector=Inspector(analysis=("source", "size", "channels", "bitpix", "stretch", "factor"),
                      parameters=("stretch_mode", "linked"))),
    backend=_execute, with_node_context=True, not_idempotent=True, is_output_node=True,
)
