"""Publish exactly the selected folder members."""

from ..workflow import Input, NodeDefinition, Output, Parameter, Preview
from ..workflow.execution.inputs import copy_collection, selected_paths

folder = Input("folder_path", "FOLDER_PATH", preview=True, display_name="Input folder")
selection = Parameter("selection", "FileSelections", default="[]", relative_to=folder,
                      display_name="Select files")
result = Output("folder_path", "FOLDER_PATH", preview=True, generated=True, members="selection",
                display_name="Selected folder",
                description="Directory containing copies of selected files.")
NODE = NodeDefinition(
    node_id="AstroPhotoExtractFiles", category="AstroPhoto/Common Nodes", display_name="Select Files",
    description="Copy selected files into a new folder, even for one selected file.",
    translations={"zh-CN": {"outputs.folder_path.description": "所选文件副本的目录路径。",
                            "title": "筛选文件", "inputs.folder_path": "输入目录", "selection": "选择文件",
                            "outputs.folder_path": "选集目录", "description": "把所选文件复制到新目录，单选仍输出目录。"}},
    inputs=(folder,), parameters=(selection,), outputs=(result,),
    components=(Preview(folder, result, default=result),),
    is_output_node=True, not_idempotent=True,
    backend=lambda ctx: copy_collection(selected_paths(ctx[folder], ctx[selection]), ctx.output_path(result),
                                        ctx.checkpoint, ctx.progress),
)
