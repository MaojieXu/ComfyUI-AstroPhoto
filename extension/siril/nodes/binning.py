"""Siril business node for binxy."""

from ..node_definition import NodeDefinition
from ..processing import edit_single_frame

DEFAULT_FACTOR = 2
DEFAULT_METHOD = "Average"


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode, StorageError

    class SirilBinPixelsNode(SirilNode):
        command = COMMANDS["binxy"]

        @classmethod
        def define_schema(cls):
            command = cls.command
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name=command.title,
                category=command.category,
                search_aliases=command.search_aliases,
                description="Combine pixel blocks. Incomplete edge blocks are discarded and WCS is cleared; integer sums may be clipped. Use care with CFA images.",
                inputs=[
                    ImagePath.Input("image_path", display_name="To process · File path"),
                    io.Int.Input("factor", default=DEFAULT_FACTOR, min=1, max=2147483647, display_name="Binning factor",
                                 tooltip="Controls the side length of each square pixel block.\n\nIncrease it to produce a smaller image; decrease it when spatial detail matters. Larger factors combine more pixels and reduce resolution, while smaller factors retain more detail but produce larger images.\n\nA factor of 1 leaves the dimensions unchanged. Incomplete blocks at the edges are discarded."),
                    io.Combo.Input("method", options=["Average", "Sum"], default=DEFAULT_METHOD, display_name="Combination method",
                                   tooltip="Choose how pixel values within each block are combined.\n\nAverage: use the mean when values should remain on a similar scale to the input.\nSum: add the values when the total signal per block is needed; integer output can clip."),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="output_path", display_name="Processed · File path", tooltip="Path of the image after pixel binning.")],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path="", factor=DEFAULT_FACTOR, method=DEFAULT_METHOD, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if (
                not isinstance(factor, int)
                or isinstance(factor, bool)
                or factor <= 0
                or factor > 2147483647
                or method not in {"Average", "Sum"}
            ):
                raise StorageError("INVALID_SIRIL_ARGUMENTS")
            owner = cls.result_scope(astrophoto_result_scope, "binxy")
            storage = cls.storage()
            with storage.formal_processing:
                result = edit_single_frame(
                    storage,
                    cls.runtime.processing_bundle.software,
                    image_path,
                    owner,
                    f"binxy {factor}" + (" -sum" if method == "Sum" else ""),
                    throw_exception_if_processing_interrupted,
                )
            return cls.path_output(result)

    return SirilBinPixelsNode


DEFINITION = NodeDefinition(
    "binxy",
    "AstroPhotoSiril_binxy",
    {
        "display_name": "像素合并",
        "description": "按方形区域合并像素。边缘不足一个完整区域的像素会被舍去；处理会清除 WCS，整数图像求和值可能被截断。CFA 图像请谨慎处理。",
        "inputs": {
            "image_path": {"name": "待处理 · 文件路径"},
            "factor": {"name": "合并系数", "tooltip": "控制每个方形像素块的边长，单位为像素。\n\n需要较小的图像时可增大系数；需要保留空间细节时可减小系数。系数越大，合并的像素越多，分辨率越低；系数越小，保留的细节越多，但图像尺寸也越大。\n\n系数为 1 时尺寸不变。边缘不足一个完整像素块的部分会被舍去。"},
            "method": {"name": "合并方式", "tooltip": "选择如何合并每个像素块内的像素值。\n\n平均：计算平均值，适用于希望输出数值与输入保持相近尺度的情况。\n求和：将像素值相加，适用于需要每个像素块总信号的情况；整数输出可能被截断。"},
        },
        "outputs": {"0": {"name": "处理结果 · 文件路径", "tooltip": "像素合并后图像的文件路径。"}},
    },
    load_node,
)
