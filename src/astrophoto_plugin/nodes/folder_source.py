"""Resolve a folder source into a path for downstream nodes."""

from .._dependencies import Input, Inspector, LocalizedText, NodeDefinition, Output, Preview, core_failure_for_host, resolve_folder


def _source_kind(source):
    try:
        from uuid import UUID

        UUID(str(source))
    except (AttributeError, TypeError, ValueError):
        return "local_folder"
    return "registered_collection"


def _execute(node, source):
    from comfy_api.latest import io

    path = resolve_folder(node.storage(), source)
    return io.NodeOutput(str(path), ui={"astrophoto_event_attrs": {"source_kind": _source_kind(source)}})


FOLDER_SOURCE = NodeDefinition(
    node_id="AstroPhotoFolderSource", category="AstroPhoto/Common Nodes",
    display_name=LocalizedText("Import Folder", "导入文件夹"),
    description=LocalizedText("Provide the absolute path of a local folder and preview the images it contains.",
                              "选择本地文件夹，预览其中包含的图像并向下游提供文件夹路径。"),
    inputs=(Input("source", "ASTRO_FOLDER_SOURCE", display_name=LocalizedText("Folder", "文件夹")),),
    outputs=(Output("folder_path", "FOLDER_PATH", display_name=LocalizedText("Source · Folder path", "来源 · 文件夹路径"),
                    tooltip=LocalizedText("Path of the selected folder.", "所选文件夹的路径。")),),
    preview=Preview.files("source", port="folder_path", cache_input="source",
                          inspector=Inspector(analysis=("source", "size", "channels", "bitpix", "stretch"),
                      parameters=("stretch_mode", "linked", "factor"))),
    backend=_execute, with_node_context=True, format_failure=core_failure_for_host,
)
