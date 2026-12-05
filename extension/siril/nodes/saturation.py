"""Adjust the HSL saturation of one RGB FITS image with Siril."""

import math
from pathlib import Path
from shutil import copyfile
from sys import float_info

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote

DEFAULT_AMOUNT = 0.0
DEFAULT_BACKGROUND = 1.0
HUES = ("hueRed", "hueOrange", "hueGreenCyan", "hueCyan", "hueBlue", "hueMagenta", "hueAll")
DEFAULT_HUE = HUES[-1]
DESCRIPTION = "Adjust saturation in one RGB FITS image, with optional background protection and hue selection."
DESCRIPTION_ZH = "调整单张 RGB FITS 图像的饱和度，可保护暗背景并限定色相范围。"
ALIASES = ["satu", "Color Saturation", "色彩饱和度"]
AMOUNT_HELP = (
    "Adjust the saturation of eligible pixels.\n\n"
    "Increase if colors look pale. Decrease if they look too strong.\n\n"
    "0 is neutral, 1 doubles HSL saturation before clipping, and −1 removes saturation within the selected range."
)
BACKGROUND_HELP = (
    "Set a lightness threshold from the green-channel median plus sigma, multiplied by this factor.\n\n"
    "Increase if background noise becomes colorful. Decrease if faint features are left out.\n\n"
    "0 disables the statistical threshold. 1 is the Siril default."
)
HUE_HELP = (
    "Choose which original hues to adjust, subject to the background threshold.\n\n"
    "All hues: 0°–360°.\nPink to red-orange: 346°–20°, across 0°.\nOrange to yellow: 21°–60°.\n"
    "Yellow-green to cyan: 61°–200°.\nCyan: 170°–200°, within the previous range.\n"
    "Cyan-blue to blue-magenta: 201°–280°.\nMagenta to pink: 281°–345°."
)


def saturation_command(amount=DEFAULT_AMOUNT, background=DEFAULT_BACKGROUND, hue=DEFAULT_HUE):
    try:
        valid = all(type(value) in (int, float) and math.isfinite(value) for value in (amount, background))
    except OverflowError:
        valid = False
    if not valid or background < 0 or hue not in HUES:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Use finite values, a nonnegative background factor, and a valid hue range.")
    return f"satu {amount:.17g} {background:.17g} {HUES.index(hue)}"


def saturation_input(info):
    if info.channels != 3:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Color saturation requires an RGB FITS image.")


def adjust_saturation(runtime, software, image_path, scope_id, amount, background, hue, interrupted):
    command = saturation_command(amount, background, hue)
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    saturation_input(original)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        result = work / "result.fit"
        if amount == 0:
            # Siril's HSL round trip can change unnormalized float pixels even at zero.
            checkpoint()
            copyfile(source, result)
        else:
            run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", command, "save result"),
                       checkpoint, timeout=3600)
        if not result.is_file():
            raise errors.StorageError("SIRIL_OUTPUT_INVALID")
        output, _ = fits.inspect_fits(result)
        check_output(original, output)
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilSaturationNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="Color Saturation",
                category=COMMANDS["satu"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="To adjust · File path",
                                    tooltip="Connect an RGB FITS image. For visual adjustment, use a stretched image. For floating-point images, Siril's HSL transform assumes values from 0 to 1."),
                    io.Float.Input("amount", default=DEFAULT_AMOUNT, min=-float_info.max, max=float_info.max,
                                   step=0.01, round=False, display_name="Saturation amount", tooltip=AMOUNT_HELP),
                    io.Float.Input("background", default=DEFAULT_BACKGROUND, min=0, max=float_info.max,
                                   step=0.01, round=False, display_name="Background protection factor", tooltip=BACKGROUND_HELP),
                    io.Combo.Input("hue", options=[DEFAULT_HUE, *HUES[:-1]], default=DEFAULT_HUE,
                                   display_name="Hue range", tooltip=HUE_HELP),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="output_path", display_name="Saturation result · File path",
                                          tooltip="RGB FITS with the saturation adjustment applied.")],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path, amount=DEFAULT_AMOUNT, background=DEFAULT_BACKGROUND,
                    hue=DEFAULT_HUE, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = adjust_saturation(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "satu"), amount, background, hue,
                    throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return SirilSaturationNode


DEFINITION = NodeDefinition(
    "satu", "AstroPhotoSiril_satu",
    {
        "display_name": "色彩饱和度", "description": DESCRIPTION_ZH,
        "inputs": {
            "image_path": {"name": "待调整 · 文件路径", "tooltip": "连接一张 RGB FITS 图像。建议在拉伸后用于视觉调色。对于浮点图像，Siril 的 HSL 变换以 0 至 1 的像素值为前提。"},
            "amount": {"name": "饱和度调整量", "tooltip": "调整符合条件的像素的饱和度。\n\n颜色太淡时提高，颜色过浓时降低。\n\n0 为中性，1 在裁剪前将 HSL 饱和度乘以 2，−1 将选中范围的饱和度降至 0。"},
            "background": {"name": "背景保护系数", "tooltip": "以绿色通道的（中位数 + σ）乘以此系数，作为亮度门槛。\n\n背景噪点被染色时提高，暗弱细节未被调整时降低。\n\n0 关闭统计阈值，1 为 Siril 默认值。"},
            "hue": {"name": "色相范围", "tooltip": "选择要调整的原始色相，像素还需高于背景门槛。\n\n全部色相：0°–360°。\n粉红至橙红：346°–20°，跨 0°。\n橙色至黄色：21°–60°。\n黄绿至青色：61°–200°。\n青色：170°–200°，属于上一色段。\n青蓝至蓝紫：201°–280°。\n洋红至粉红：281°–345°。"},
        },
        "outputs": {"0": {"name": "饱和度调整结果 · 文件路径", "tooltip": "已应用饱和度调整的 RGB FITS 图像。"}},
    },
    load_node,
    {"title": "Color Saturation", "title_zh": "色彩饱和度", "description": DESCRIPTION,
     "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES},
)
