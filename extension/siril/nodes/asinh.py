"""Apply Siril's arcsinh stretch to a single image."""

import math
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote

DEFAULT_STRENGTH = 10.0
DEFAULT_OFFSET = 0.0
DEFAULT_HUMAN = False
DEFAULT_CLIP = "rgbblend"
CLIP_MODES = ("rgbblend", "clip", "globalrescale")
FLOAT32_MAX = 3.4028234663852886e38
OFFSET_MAX = 0.9999999403953552

DESCRIPTION = "Apply an inverse hyperbolic sine stretch to a single mono or RGB image."
DESCRIPTION_ZH = "对单张单通道或 RGB 图像应用反双曲正弦拉伸。"
ALIASES = ["asinh", "Asinh Stretch", "反双曲正弦拉伸"]


def asinh_command(strength=DEFAULT_STRENGTH, offset=DEFAULT_OFFSET, human=DEFAULT_HUMAN, clip=DEFAULT_CLIP):
    try:
        valid = all(type(value) in (int, float) and math.isfinite(value) for value in (strength, offset))
    except OverflowError:
        valid = False
    if not valid or not 1 <= strength <= FLOAT32_MAX or not 0 <= offset <= OFFSET_MAX or type(human) is not bool or clip not in CLIP_MODES:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid Asinh stretch parameters")
    flag = "-human " if human else ""
    return f"asinh {flag}{strength:.17g} {offset:.17g} -clipmode={clip}"


def stretch_asinh(runtime, software, image_path, scope_id, strength, offset, human, clip, interrupted):
    command = asinh_command(strength, offset, human, clip)
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_OUTPUT_INVALID")
        output, _ = fits.inspect_fits(result)
        check_output(original, output)
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilAsinhNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="Asinh Stretch", category=COMMANDS["asinh"].category,
                description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="To stretch · File path", tooltip="Connect one mono or RGB FITS image. Demosaic CFA images before color processing."),
                    io.Float.Input("strength", default=DEFAULT_STRENGTH, min=1.0, max=FLOAT32_MAX, step=0.1, round=False,
                        display_name="Stretch strength", tooltip="Control the strength of the arcsinh stretch.\n\nIncrease to reveal fainter signal; decrease when the background or noise becomes too prominent. Larger values usually brighten faint details more.\n\nThe minimum is 1; 10 is the AstroPhoto initial value."),
                    io.Float.Input("offset", default=DEFAULT_OFFSET, min=0.0, max=OFFSET_MAX, step=0.001, round=False,
                        display_name="Black point offset", tooltip="Set the black point in normalized pixel values.\n\nIncrease to darken an overly bright background; decrease when faint shadows are lost. Larger values discard more dark detail.\n\nThe value must be below 1 to avoid division by zero in Siril."),
                    io.Boolean.Input("human", default=DEFAULT_HUMAN, display_name="Human-weighted luminance", tooltip="Choose the RGB luminance weights used for the stretch.\n\nOn: weight channels according to human visual sensitivity.\nOff: weight RGB channels equally.\n\nThis choice does not affect single-channel images."),
                    io.Combo.Input("clip", options=list(CLIP_MODES), default=DEFAULT_CLIP, display_name="Highlight handling", tooltip="Choose how to handle bright RGB pixels.\n\nRGB blend: use Siril's default RGB blending.\nClip: limit channel values to the available range.\nGlobal rescale: use the image-wide maximum for scaling.\n\nSiril's per-pixel rescale mode is unavailable because it can leave floating-point RGB images unchanged."),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="output_path", display_name="Stretch result · File path", tooltip="The stretched FITS image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path, strength=DEFAULT_STRENGTH, offset=DEFAULT_OFFSET, human=DEFAULT_HUMAN,
                    clip=DEFAULT_CLIP, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = stretch_asinh(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "asinh"), strength, offset, human, clip,
                    throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return SirilAsinhNode


DEFINITION = NodeDefinition(
    "asinh", "AstroPhotoSiril_asinh",
    {
        "display_name": "反双曲正弦拉伸", "description": DESCRIPTION_ZH,
        "inputs": {
            "image_path": {"name": "待拉伸 · 文件路径", "tooltip": "连接一张单通道或 RGB FITS 图像。进行彩色处理前应先对 CFA 图像去马赛克。"},
            "strength": {"name": "拉伸强度", "tooltip": "控制反双曲正弦拉伸的强度。\n\n暗弱信号不明显时可提高；背景或噪声过于突出时可降低。数值越大通常越能提亮暗弱细节。\n\n最小值为 1；10 是 AstroPhoto 的初始值。"},
            "offset": {"name": "黑点偏移", "tooltip": "以归一化像素值设置黑点。\n\n背景过亮时可提高；暗部细节丢失时可降低。数值越大会舍弃越多暗部细节。\n\n数值必须小于 1，以避免 Siril 计算时除以零。"},
            "human": {"name": "人眼亮度权重", "tooltip": "选择拉伸时计算 RGB 亮度所用的权重。\n\n开启：按人眼视觉灵敏度为各通道加权。\n关闭：RGB 通道使用相同权重。\n\n此选项对单通道图像没有影响。"},
            "clip": {"name": "高光处理方式", "tooltip": "选择如何处理过亮的 RGB 像素。\n\nRGB 混合：使用 Siril 默认的 RGB 混合方式。\n裁剪：将通道值限制在可用范围内。\n全局缩放：使用整张图像的最大值进行缩放。\n\nSiril 的逐像素缩放模式可能使浮点 RGB 图像保持不变，因此暂不提供。"},
        },
        "outputs": {"0": {"name": "拉伸结果 · 文件路径", "tooltip": "应用拉伸后的 FITS 图像。"}},
    },
    load_node,
    {"title": "Asinh Stretch", "title_zh": "反双曲正弦拉伸", "description": DESCRIPTION,
     "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES},
)
