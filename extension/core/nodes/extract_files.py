"""Copy selected files into a workflow-scoped result folder."""

from .._dependencies import (
    Input, Inspector, LocalizedText, NodeDefinition, Output, Preview,
    extract_failure_for_host, extract_files, extract_stage, result_scope,
)


def _selected_count(selection):
    import json

    try:
        names = json.loads(selection)
    except (TypeError, ValueError):
        return 0
    return len(names) if isinstance(names, list) else 0


def path_available(directory):
    return bool(str(directory))


def _hidden():
    from comfy_api.latest import io

    return (io.Hidden.unique_id,)


def _execute(node, folder_path, selection, astrophoto_result_scope=""):
    from comfy.model_management import throw_exception_if_processing_interrupted
    from comfy_api.latest import ComfyAPISync, io
    from comfy_execution.graph_utils import ExecutionBlocker

    with extract_stage("resolve_scope"):
        owner = result_scope(astrophoto_result_scope, node.hidden.extra_pnginfo, node.hidden.unique_id)
    with extract_stage("open_storage"):
        storage = node.storage()
    directory, single_file = extract_files(
        storage, folder_path, selection, owner, throw_exception_if_processing_interrupted,
        ComfyAPISync().execution.set_progress,
    )
    file_path = str(single_file) if single_file is not None else None
    return io.NodeOutput(
        file_path if file_path is not None else ExecutionBlocker(None),
        str(directory),
        ui={
            "astrophoto_paths": [file_path, str(directory)],
            "astrophoto_event_attrs": {"selected_count": _selected_count(selection),
                                       "output_file_available": bool(path_available(directory))},
        },
    )


EXTRACT_FILES = NodeDefinition(
    node_id="AstroPhotoExtractFiles", category="AstroPhoto/Common Nodes",
    display_name=LocalizedText("Extract Files", "提取文件"),
    description=LocalizedText("Select files from a folder and copy them to a result folder.",
                              "从文件夹中选择文件并复制到结果文件夹。"),
    inputs=(Input("folder_path", "FOLDER_PATH", display_name=LocalizedText("Extract from · Folder path", "待提取 · 文件夹路径")),
            Input("selection", "ASTRO_FILE_SELECTION", display_name=LocalizedText("Select files", "选择文件"))),
    extra_inputs=(Input("astrophoto_result_scope", "String", default="", optional=True, socketless=True),),
    outputs=(
        Output("file_path", "IMAGE_PATH", display_name=LocalizedText("Extracted · File path", "提取结果 · 文件路径"),
               tooltip=LocalizedText("Path of the extracted file when exactly one is selected.", "仅选择一个文件时，输出该文件的路径。")),
        Output("folder_path", "FOLDER_PATH", display_name=LocalizedText("Extracted · Folder path", "提取结果 · 文件夹路径"),
               tooltip=LocalizedText("Folder containing the selected files.", "包含所选文件的文件夹路径。")),
    ),
    preview=Preview.files("inputs", port="folder_path", cache_input="folder_path",
                          inspector=Inspector(analysis=("source", "size", "channels", "bitpix", "stretch"),
                      parameters=("stretch_mode", "linked", "factor"))),
    backend=_execute, with_node_context=True, hidden=_hidden,
    not_idempotent=True, is_output_node=True, format_failure=extract_failure_for_host,
)
