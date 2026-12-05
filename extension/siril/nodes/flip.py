"""Flip one image using Siril without changing the source file."""

from .._dependencies import errors
from ..node_definition import NodeDefinition
from ..processing import edit_single_frame

MODES = {"vertical": "mirrorx", "horizontal": "mirrory"}
DEFAULT_DIRECTION = "vertical"


def flip_command(direction):
    command = MODES.get(direction) if isinstance(direction, str) else None
    if command is None:
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Invalid flip direction")
    return command


def flip_image(runtime, software, image_path, scope, direction, interrupted):
    return edit_single_frame(runtime, software, image_path, scope, flip_command(direction), interrupted)


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilFlipNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name="Flip Image",
                category=COMMANDS["mirrorx"].category,
                description="Flip one image vertically or horizontally.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[
                    ImagePath.Input("image_path", display_name="Input · File path"),
                    io.Combo.Input(
                        "direction", options=list(MODES), default=DEFAULT_DIRECTION, display_name="Direction",
                        tooltip="Choose the direction in which to mirror the image.\n\nTop to bottom: swap the top and bottom of the image.\nLeft to right: swap the left and right sides of the image.",
                    ),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="output_path", display_name="Flipped · File path", tooltip="Path of the flipped image.")],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path, direction=DEFAULT_DIRECTION, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = flip_image(
                    storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "flip"), direction,
                    throw_exception_if_processing_interrupted,
                )
            return cls.path_output(result)

    return SirilFlipNode


DEFINITION = NodeDefinition(
    "mirrorx", "AstroPhotoSiril_flip",
    {
        "display_name": "翻转图像",
        "description": "上下或左右翻转单张图像。",
        "inputs": {
            "image_path": {"name": "待翻转 · 文件路径"},
            "direction": {"name": "翻转方向", "tooltip": "选择图像的翻转方向。\n\n上下：交换图像的上方和下方。\n左右：交换图像的左侧和右侧。"},
        },
        "outputs": {"0": {"name": "翻转结果 · 文件路径", "tooltip": "翻转后图像的文件路径。"}},
    },
    load_node,
    {
        "id": "flip", "title": "Flip Image", "title_zh": "翻转图像",
        "description": "Flip one image vertically or horizontally.",
        "description_zh": "上下或左右翻转单张图像。",
        "search_aliases": ["flip", "mirrorx", "mirrory", "Flip Image", "翻转图像"],
    },
)
