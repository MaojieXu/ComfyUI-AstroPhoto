"""Collect a formal workflow result in the asset library."""

from comfy_api.latest import io

from ....astrophoto.workflow.results import collect_formal_result
from ....astrophoto.workflow.node_definition import Input, LocalizedText, NodeDefinition, Output
from ....astrophoto.workflow.preview.definition import Preview


def _execute(node, formal_result):
    from comfy.model_management import throw_exception_if_processing_interrupted

    asset = collect_formal_result(node.storage(), formal_result, checkpoint=throw_exception_if_processing_interrupted)
    return io.NodeOutput(asset["id"], ui={"astrophoto_asset_id": [asset["id"]]})


COLLECT_RESULT = NodeDefinition(
    node_id="AstroPhotoCollectResult", category="AstroPhoto/Common Nodes",
    display_name=LocalizedText("Collect Result", "结果入库"),
    description=LocalizedText("Add the formal result of this workflow run to the asset library.",
                              "将这次工作流的正式结果加入素材库。"),
    inputs=(Input("formal_result", "ASTROPHOTO_FORMAL_RESULT",
                  display_name=LocalizedText("Formal result", "正式结果")),),
    outputs=(Output("asset_id", "String", display_name=LocalizedText("Asset ID", "素材 ID"),
                    tooltip=LocalizedText("Identifier of the collected library asset.", "入库素材的标识。")),),
    preview=Preview.files("result", result_key="astrophoto_asset_id"),
    backend=_execute, with_node_context=True, not_idempotent=True, is_output_node=True,
)
