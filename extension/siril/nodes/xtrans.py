"""Siril business node for fix xtrans."""

from ..node_definition import NodeDefinition
from ..processing import edit_single_frame

XTRANS_FAILURES = (
    "No information available in preferences",
    "This CFA pattern cannot be handled",
    "Sample box cannot be bigger than the image",
    "AF box cannot be bigger than the image",
)


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilFixXTransNode(SirilNode):
        command = COMMANDS["fix_xtrans"]

        @classmethod
        def define_schema(cls):
            source = ImagePath.Input("image_path", display_name="To correct · File path")
            fields = [cls.scope_input()]
            output = ImagePath.Output(id="output_path", display_name="Corrected · File path", tooltip="Path of the corrected X-Trans image.")
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name=cls.command.title,
                category=cls.command.category,
                search_aliases=cls.command.search_aliases,
                description=cls.command.description,
                inputs=[source, *fields],
                outputs=[output],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            owner = cls.result_scope(astrophoto_result_scope, "fix-xtrans")
            storage = cls.storage()
            with storage.formal_processing:
                result = edit_single_frame(
                    storage,
                    cls.runtime.processing_bundle.software,
                    image_path,
                    owner,
                    "fix_xtrans",
                    throw_exception_if_processing_interrupted,
                    failure_messages=XTRANS_FAILURES,
                )
            return cls.path_output(result)

    return SirilFixXTransNode


DEFINITION = NodeDefinition(
    "fix_xtrans",
    "AstroPhotoSiril_fix_xtrans",
    {
        "display_name": "X-Trans 伪影修正",
        "description": "修正富士 X-Trans 暗场或偏置场中由自动对焦像素造成的区域伪影。",
        "inputs": {"image_path": {"name": "待修正 · 文件路径"}},
        "outputs": {"0": {"name": "修正结果 · 文件路径", "tooltip": "修正后 X-Trans 图像的文件路径。"}},
    },
    load_node,
)
