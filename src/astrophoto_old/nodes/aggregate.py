"""Collect individual files and first-level folder members."""

from ..workflow import MultiInput, NodeDefinition, Output
from ..workflow.execution.inputs import copy_collection

files = MultiInput("files", "IMAGE_PATH", prefix="file", display_name="Files")
folders = MultiInput("folders", "FOLDER_PATH", prefix="folder", display_name="Folders")
result = Output("folder_path", "FOLDER_PATH", preview=True, generated=True, members="aggregate",
                display_name="Collected folder",
                description="Directory containing the collected files.")
NODE = NodeDefinition(
    node_id="AstroPhotoAggregate", category="AstroPhoto/Common Nodes", display_name="Collect Files",
    description="Collect files and first-level folder members. Keep originals and suffix duplicate names.",
    translations={"zh-CN": {"outputs.folder_path.description": "汇集文件的目录路径。",
                            "title": "汇集文件", "files": "文件", "folders": "目录", "folder_path": "汇集目录",
                            "description": "汇集文件和目录首层成员，保留原件，同名文件增加后缀。"}},
    inputs=(files, folders), outputs=(result,), is_output_node=True, not_idempotent=True,
    bind_env=lambda storage: storage.node_results.root,
    backend=lambda ctx: copy_collection((*ctx[files], *ctx[folders]), ctx.output_path(result), ctx.checkpoint,
                                        ctx.progress, results_root=ctx.env),
)
