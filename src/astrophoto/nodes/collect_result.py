"""Submit a single image to the library on formal execution only."""

from ..workflow import Input, NodeDefinition, Parameter
from ._dependencies import image_import

source = Input("source", "IMAGE_PATH", preview=True, display_name="Image")
catalog = Parameter("catalog", "ImportCatalog", default="", display_name="Import settings")
NODE = NodeDefinition(
    node_id="AstroPhotoCollectResult", category="AstroPhoto/Common Nodes",
    display_name="Collect Result", description="Import an image result or master frame into the library.",
    translations={"zh-CN": {"title": "结果入库", "source": "输入图像", "catalog": "入库设置",
                            "description": "将图像结果或主帧导入素材库。"}},
    inputs=(source,), parameters=(catalog,), bind_env=image_import, receipt_key="astrophoto_import_task",
    is_output_node=True, not_idempotent=True,
    backend=lambda ctx: ctx.env(ctx[source], ctx[catalog]),
)
