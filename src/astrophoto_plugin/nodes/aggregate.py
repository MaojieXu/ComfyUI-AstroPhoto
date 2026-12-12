"""Collect inputs into a single workflow-scoped folder."""

from .._dependencies import (
    Input, Inspector, LocalizedText, NodeDefinition, Output, Port, Preview, collect_files, core_failure_for_host, result_scope,
)


def _files(id, **text):
    from comfy_api.latest import io

    return io.Autogrow.Input(id, template=io.Autogrow.TemplatePrefix(
        io.Custom("IMAGE_PATH").Input("file", display_name="Collect · File path", optional=True),
        prefix="file", min=1, max=100,
    ), **text)


def _folders(id, **text):
    from comfy_api.latest import io

    return io.Autogrow.Input(id, template=io.Autogrow.TemplatePrefix(
        io.Custom("FOLDER_PATH").Input("folder", display_name="Collect · Folder path", optional=True),
        prefix="folder", min=1, max=100,
    ), **text)


def _hidden():
    from comfy_api.latest import io

    return (io.Hidden.unique_id,)


def _execute(node, files=None, folders=None, astrophoto_result_scope=""):
    from comfy.model_management import throw_exception_if_processing_interrupted
    from comfy_api.latest import ComfyAPISync, io

    entries = [value for group in (files or {}, folders or {}) for _, value in
               sorted(group.items(), key=lambda item: int(''.join(filter(str.isdigit, item[0]))))]
    owner = result_scope(astrophoto_result_scope, node.hidden.extra_pnginfo, node.hidden.unique_id)
    directory = collect_files(
        node.storage(), entries, owner, throw_exception_if_processing_interrupted,
        ComfyAPISync().execution.set_progress,
    )
    path = str(directory)
    return io.NodeOutput(path, ui={
        "astrophoto_paths": [path],
        "astrophoto_event_attrs": {"input_count": len(entries), "output_file_available": bool(path)},
    })


AGGREGATE = NodeDefinition(
    node_id="AstroPhotoAggregate", category="AstroPhoto/Common Nodes",
    display_name=LocalizedText("Collect Files", "汇集文件"),
    description=LocalizedText(
        "Copy files and first-level folder contents into one temporary folder. Keep the originals and add suffixes to duplicate file names.",
        "复制文件并保留原文件。文件夹只取第一层，同名文件自动加后缀。",
    ),
    inputs=(Port("files", _files, LocalizedText("To collect · File path", "待汇集 · 文件路径")),
            Port("folders", _folders, LocalizedText("To collect · Folder path", "待汇集 · 文件夹路径"))),
    extra_inputs=(Input("astrophoto_result_scope", "String", default="", optional=True, socketless=True),),
    outputs=(Output("folder_path", "FOLDER_PATH",
                    display_name=LocalizedText("Collected · Folder path", "汇集结果 · 文件夹路径"),
                    tooltip=LocalizedText("Folder containing the collected files.", "包含汇集文件的文件夹路径。")),),
    preview=Preview.files("inputs",
                          inspector=Inspector(analysis=("source", "size", "channels", "bitpix", "stretch"),
                      parameters=("stretch_mode", "linked", "factor"))),
    backend=_execute, with_node_context=True, hidden=_hidden,
    not_idempotent=True, is_output_node=True, format_failure=core_failure_for_host,
)
