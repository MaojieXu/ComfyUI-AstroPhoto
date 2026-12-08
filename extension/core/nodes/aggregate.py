"""Collect inputs into a single workflow-scoped folder."""

from comfy_api.latest import io

from ....astrophoto.workflow.execution.inputs import collect_files, result_scope
from ....astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output, Port
from ....astrophoto.workflow.preview.definition import Preview
from ....astrophoto.host.scientific_node import FolderPath, ImagePath


def _files(id, **text):
    return io.Autogrow.Input(id, template=io.Autogrow.TemplatePrefix(
        ImagePath.Input("file", display_name="Collect · File path", optional=True), prefix="file", min=1, max=100,
    ), **text)


def _folders(id, **text):
    return io.Autogrow.Input(id, template=io.Autogrow.TemplatePrefix(
        FolderPath.Input("folder", display_name="Collect · Folder path", optional=True), prefix="folder", min=1, max=100,
    ), **text)


def _execute(node, files=None, folders=None, astrophoto_result_scope=""):
    from comfy.model_management import throw_exception_if_processing_interrupted
    from comfy_api.latest import ComfyAPISync

    entries = [value for group in (files or {}, folders or {}) for _, value in
               sorted(group.items(), key=lambda item: int(''.join(filter(str.isdigit, item[0]))))]
    owner = result_scope(astrophoto_result_scope, node.hidden.extra_pnginfo, node.hidden.unique_id)
    directory = collect_files(
        node.storage(), entries, owner, throw_exception_if_processing_interrupted,
        ComfyAPISync().execution.set_progress,
    )
    path = str(directory)
    return io.NodeOutput(path, ui={"astrophoto_paths": [path]})


AGGREGATE = NodeDefinition(
    node_id="AstroPhotoAggregate", category="AstroPhoto/Common Nodes",
    display_name=LocalizedText("Collect Files", "汇集文件"),
    description=LocalizedText(
        "Copy files and first-level folder contents into one temporary folder. Keep the originals and add suffixes to duplicate file names.",
        "将文件和目录第一层的文件复制到同一临时目录，保留原件并为重名文件加后缀。",
    ),
    inputs=(Port("files", _files, LocalizedText("Files to collect", "待汇集文件")),
            Port("folders", _folders, LocalizedText("Folders to collect", "待汇集文件夹"))),
    extra_inputs=(Input("astrophoto_result_scope", "String", default="", optional=True, socketless=True),),
    outputs=(Output("folder_path", "FOLDER_PATH",
                    display_name=LocalizedText("Collected · Folder path", "汇集 · 文件夹路径"),
                    tooltip=LocalizedText("Folder containing the collected files.", "包含汇集文件的目录。")),),
    preview=Preview.files("inputs", action="copy"),
    backend=_execute, with_node_context=True, hidden=lambda: (io.Hidden.unique_id,),
    not_idempotent=True, is_output_node=True,
)
