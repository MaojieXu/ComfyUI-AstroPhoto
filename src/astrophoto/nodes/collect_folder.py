"""Submit a subframe collection to the library on formal execution only."""

from ..workflow import Input, NodeDefinition, Parameter
from ._dependencies import folder_import

source = Input("source", "FOLDER_PATH", preview=True, display_name="Folder")
catalog = Parameter("catalog", "ImportCatalog", default="", display_name="Import settings")
NODE = NodeDefinition(
    node_id="AstroPhotoCollectFolder", category="AstroPhoto/Common Nodes",
    display_name="Collect Folder", description="Import one folder as a subframe collection into the library.",
    translations={"zh-CN": {"title": "目录入库", "source": "输入目录", "catalog": "入库设置",
                            "description": "将输入目录作为一个子帧集合导入素材库。"}},
    inputs=(source,), parameters=(catalog,), bind_env=folder_import, receipt_key="astrophoto_import_task",
    is_output_node=True, not_idempotent=True,
    backend=lambda ctx: ctx.env(ctx[source], ctx[catalog]),
)
