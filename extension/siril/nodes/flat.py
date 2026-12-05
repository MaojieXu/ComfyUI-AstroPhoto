"""Equalize CFA channels in a single flat."""

from ..node_definition import NodeDefinition
from ..processing import edit_single_frame


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilGreyFlatNode(SirilNode):
        @classmethod
        def define_schema(cls):
            command = COMMANDS["grey_flat"]
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name=command.title,
                category=command.category,
                search_aliases=command.search_aliases,
                description=command.description,
                inputs=[ImagePath.Input("image_path", display_name="To equalize · File path"), cls.scope_input()],
                outputs=[ImagePath.Output(id="output_path", display_name="Equalized · File path", tooltip="Path of the equalized flat image.")],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path="", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = edit_single_frame(
                    storage,
                    cls.runtime.processing_bundle.software,
                    image_path,
                    cls.result_scope(astrophoto_result_scope, "grey-flat"),
                    "grey_flat",
                    throw_exception_if_processing_interrupted,
                )
            return cls.path_output(result)

    return SirilGreyFlatNode


DEFINITION = NodeDefinition(
    "grey_flat",
    "AstroPhotoSiril_grey_flat",
    {
        "display_name": "CFA 平场通道均衡",
        "description": "均衡 CFA 平场各颜色通道的平均亮度，帮助减少校准时的色偏。校准图像节点也提供此选项。",
        "inputs": {"image_path": {"name": "待均衡 · 文件路径"}},
        "outputs": {"0": {"name": "均衡结果 · 文件路径", "tooltip": "均衡后平场图像的文件路径。"}},
    },
    load_node,
)
