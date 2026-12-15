"""Reference one selected file without making a copy."""

from ..assets.fits import SUFFIXES
from ..workflow import Input, NodeDefinition, Output, Parameter, Preview
from ..workflow.execution.inputs import selected_paths

folder = Input("folder_path", "FOLDER_PATH", preview=True, display_name="Input folder")
selection = Parameter("selection", "FileSelection", default="", relative_to=folder,
                      display_name="Select file")
result = Output("file_path", "IMAGE_PATH", preview=True, members="single",
                display_name="Selected file",
                description="Original path of the selected file.")
NODE = NodeDefinition(
    node_id="AstroPhotoExtractFile", category="AstroPhoto/Common Nodes", display_name="Extract File",
    description="Return one selected file from the connected folder.",
    translations={"zh-CN": {"outputs.file_path.description": "所选文件的原路径。",
                            "title": "提取单图", "inputs.folder_path": "输入目录", "selection": "选择文件",
                            "outputs.file_path": "文件路径", "description": "从输入目录中选择一张图并返回原路径。"}},
    inputs=(folder,), parameters=(selection,), outputs=(result,),
    components=(Preview(result),),
    backend=lambda ctx: str(selected_paths(ctx[folder], ctx[selection], suffixes=SUFFIXES)[0]),
)
