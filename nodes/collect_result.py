"""ComfyUI adapter for collecting a formal result in the asset library."""

from comfy_api.latest import io

from ..astrophoto.workflow.results import collect_formal_result
from .scientific import ScientificNode

FormalResult = io.Custom("ASTROPHOTO_FORMAL_RESULT")


class AstroPhotoCollectResult(ScientificNode, io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="AstroPhotoCollectResult", display_name="Collect Result", category="AstroPhoto/Common Nodes",
            description="Add the formal result of this workflow run to the asset library.",
            inputs=[FormalResult.Input("formal_result", display_name="Formal result")],
            outputs=[io.String.Output(id="asset_id", display_name="Asset ID", tooltip="Identifier of the collected library asset.")],
            is_output_node=True, not_idempotent=True,
        )

    @classmethod
    def execute(cls, formal_result):
        from comfy.model_management import throw_exception_if_processing_interrupted

        asset = collect_formal_result(cls.storage(), formal_result, checkpoint=throw_exception_if_processing_interrupted)
        return io.NodeOutput(asset["id"], ui={"astrophoto_asset_id": [asset["id"]]})
