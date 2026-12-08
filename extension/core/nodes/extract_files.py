"""Copy selected files into a workflow-scoped result folder."""

from comfy_api.latest import io
from comfy_execution.graph_utils import ExecutionBlocker

from ....astrophoto.workflow.execution.inputs import extract_files, result_scope
from ....astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output
from ....astrophoto.workflow.preview.definition import Preview


def _execute(node, folder_path, selection, astrophoto_result_scope=""):
    from comfy.model_management import throw_exception_if_processing_interrupted
    from comfy_api.latest import ComfyAPISync

    owner = result_scope(astrophoto_result_scope, node.hidden.extra_pnginfo, node.hidden.unique_id)
    directory, single_file = extract_files(
        node.storage(), folder_path, selection, owner, throw_exception_if_processing_interrupted,
        ComfyAPISync().execution.set_progress,
    )
    file_path = str(single_file) if single_file is not None else None
    return io.NodeOutput(
        file_path if file_path is not None else ExecutionBlocker(None),
        str(directory),
        ui={"astrophoto_paths": [file_path, str(directory)]},
    )


EXTRACT_FILES = NodeDefinition(
    node_id="AstroPhotoExtractFiles", category="AstroPhoto/Common Nodes",
    display_name=LocalizedText("Extract Files", "提取文件"),
    description=LocalizedText("Select files from a folder and copy them to a result folder.",
                              "从文件夹选择文件并复制到结果目录。"),
    inputs=(Input("folder_path", "FOLDER_PATH", display_name=LocalizedText("Extract from · Folder path", "提取自 · 文件夹路径")),
            Input("selection", "ASTRO_FILE_SELECTION", display_name=LocalizedText("Select files", "选择文件"))),
    extra_inputs=(Input("astrophoto_result_scope", "String", default="", optional=True, socketless=True),),
    outputs=(
        Output("file_path", "IMAGE_PATH", display_name=LocalizedText("Extracted · File path", "提取 · 文件路径"),
               tooltip=LocalizedText("Path of the extracted file when exactly one is selected.", "只选择一份时的文件路径。")),
        Output("folder_path", "FOLDER_PATH", display_name=LocalizedText("Extracted · Folder path", "提取 · 文件夹路径"),
               tooltip=LocalizedText("Folder containing the selected files.", "包含所选文件的目录。")),
    ),
    preview=Preview.files("inputs", port="folder_path", selection="selection", action="copy"),
    backend=_execute, with_node_context=True, hidden=lambda: (io.Hidden.unique_id,),
    not_idempotent=True, is_output_node=True,
)
