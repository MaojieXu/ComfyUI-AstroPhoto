"""Siril automatic generalized hyperbolic stretch for a single image."""

import math
from pathlib import Path
from sys import float_info

from .._dependencies import errors, fits as frame_io, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, publish_frame, run_script, script_target
from ..session import quote


DEFAULTS = {"shadowsclip": 0.0, "stretchamount": 2.0, "b": 13.0, "lp": 0.0, "hp": 0.7, "linked": True}
DESCRIPTION = "Stretch one image using a generalized hyperbolic curve focused on its measured background."
DESCRIPTION_ZH = "根据图像背景自动确定对称点，使用广义双曲曲线拉伸单张图像。"
HELP = {
    "shadowsclip": "Control the symmetry point relative to the image median, in standard deviations.\n\nIncrease it to focus the stretch on brighter values; decrease it to focus on darker values.\n\nVery large offsets can make the curve invalid for the input image. This is a symmetry point, not a black clipping point.",
    "stretchamount": "Control the strength of the generalized hyperbolic stretch.\n\nIncrease it when the result is too faint; decrease it when the stretch is too strong.\n\nZero applies no stretch, but Siril still clamps input pixels to 0–1. Some values, including negative values, can produce an invalid result.",
    "b": "Control the curve shape near the symmetry point.\n\nThe default 13 concentrates the stretch near that point. Adjust it to change how broadly the curve acts.\n\nSiril accepts values from -5 to 15 and treats values with magnitude below 0.001 as zero.",
    "lp": "Control the lower linear region that protects shadows.\n\nIncrease it to extend protection to brighter shadows; decrease it to allow the curve to act on more dark values.\n\nThe valid input range is 0–1. If it exceeds the image-dependent symmetry point, Siril can produce invalid pixels.",
    "hp": "Control the upper linear region that protects highlights.\n\nDecrease it to extend protection to darker highlights; increase it to let the curve act on more bright values.\n\nThe valid input range is 0–1. If it is below the image-dependent symmetry point, Siril can produce invalid pixels.",
    "linked": "Control how the symmetry point is calculated across RGB channels.\n\nOn: use the average channel median and sigma for a common curve.\nOff: compute the symmetry point independently for each channel; color balance may change.\n\nA monochrome image has only one channel.",
}
HELP_ZH = {
    "shadowsclip": "控制对称点相对于图像中位数的位置，单位为标准差。\n\n增大可将拉伸重点移向较亮区域；减小可移向较暗区域。\n\n偏移过大可能使该图像的曲线无效；此值控制对称点，不是黑场裁剪点。",
    "stretchamount": "控制广义双曲拉伸的强度。\n\n结果过暗时可尝试增大；拉伸过强时可尝试减小。\n\n0 表示不进行拉伸，但 Siril 仍会将输入像素限制在 0–1。某些数值（包括负值）可能产生无效结果。",
    "b": "控制对称点附近的曲线形状。\n\n默认值 13 使拉伸集中在对称点附近；可调整此值改变曲线作用的范围。\n\nSiril 接受 -5 至 15，绝对值小于 0.001 时按 0 处理。",
    "lp": "控制保护阴影的低值线性区域。\n\n增大可将保护范围扩展到更亮的暗部；减小可让曲线影响更多暗部。\n\n输入范围为 0–1。若高于根据图像计算出的对称点，Siril 可能产生无效像素。",
    "hp": "控制保护高光的高值线性区域。\n\n减小可将保护范围扩展到更暗的亮部；增大可让曲线影响更多亮部。\n\n输入范围为 0–1。若低于根据图像计算出的对称点，Siril 可能产生无效像素。",
    "linked": "控制 RGB 通道如何计算对称点。\n\n开启：对各通道的中位数和标准差取平均，使用同一条曲线。\n关闭：分别计算各通道的对称点，可能改变色彩平衡。\n\n单色图像只有一个通道。",
}


def autoghs_command(*, shadowsclip=0.0, stretchamount=2.0, b=13.0, lp=0.0, hp=0.7, linked=True):
    values = (shadowsclip, stretchamount, b, lp, hp)
    if (type(linked) is not bool or any(isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) for value in values) or not -5 <= b <= 15
            or not 0 <= lp <= 1 or not 0 <= hp <= 1):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid automatic GHS parameters.")
    n = lambda value: format(value, ".17g")
    return f"autoghs {'-linked ' if linked else ''}{n(shadowsclip)} {n(stretchamount)} -b={n(b)} -lp={n(lp)} -hp={n(hp)}"


def check_finite_image(path):
    """Reject incomplete numeric results before they can replace a valid result."""
    import numpy as np
    from astropy.io import fits

    try:
        with fits.open(path, memmap=False) as hdus:
            _, image = frame_io.image_hdu(hdus)
            data = image.data
            # Iterate along the first axis to avoid allocating another full-image mask.
            for plane in data:
                if not np.isfinite(plane).all():
                    raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Automatic GHS produced non-finite pixels; adjust its parameters.")
    except (OSError, ValueError, TypeError) as exc:
        raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Automatic GHS produced an unreadable image.") from exc


def stretch(runtime, software, image_path, scope_id, interrupted, **values):
    command = autoghs_command(**values)
    _, source = locations.resolve_input(runtime, image_path)
    source_info, _ = frame_io.inspect_fits(source)
    if source_info.channels not in (1, 3):
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect a monochrome or RGB image.")
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Siril did not produce a stretched image.")
        result_info, _ = frame_io.inspect_fits(result)
        if (result_info.width, result_info.height, result_info.channels) != (source_info.width, source_info.height, source_info.channels):
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "The stretched image has an unexpected layout.")
        check_finite_image(result)
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class AutoGHSNode(SirilNode):
        @classmethod
        def define_schema(cls):
            fields = [
                io.Float.Input("shadowsclip", default=DEFAULTS["shadowsclip"], min=-float_info.max, max=float_info.max, step=0.01, round=False, display_name="Symmetry offset (σ)", tooltip=HELP["shadowsclip"]),
                io.Float.Input("stretchamount", default=DEFAULTS["stretchamount"], min=-float_info.max, max=float_info.max, step=0.01, round=False, display_name="Stretch strength D", tooltip=HELP["stretchamount"]),
                io.Float.Input("b", default=DEFAULTS["b"], min=-5, max=15, step=0.01, round=False, display_name="Local intensity B", tooltip=HELP["b"]),
                io.Float.Input("lp", default=DEFAULTS["lp"], min=0, max=1, step=0.01, round=False, display_name="Shadow protection LP", tooltip=HELP["lp"]),
                io.Float.Input("hp", default=DEFAULTS["hp"], min=0, max=1, step=0.01, round=False, display_name="Highlight protection HP", tooltip=HELP["hp"]),
                io.Boolean.Input("linked", default=DEFAULTS["linked"], display_name="Link RGB channels", tooltip=HELP["linked"]),
            ]
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="Automatic Generalized Hyperbolic Stretch",
                category=COMMANDS["autoghs"].category, description=DESCRIPTION,
                search_aliases=["autoghs", "Auto GHS", "自动广义双曲拉伸"],
                inputs=[ImagePath.Input("image_path", display_name="To stretch · File path", tooltip="Connect one monochrome or RGB FITS image."), *fields, cls.scope_input()],
                outputs=[ImagePath.Output(id="output_path", display_name="Stretched · File path", tooltip="Path of the stretched FITS image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path, astrophoto_result_scope="", **values):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                output = stretch(storage, cls.runtime.processing_bundle.software, image_path,
                                 cls.result_scope(astrophoto_result_scope, "autoghs"),
                                 throw_exception_if_processing_interrupted, **values)
            return cls.path_output(output)

    return AutoGHSNode


DEFINITION = NodeDefinition(
    "autoghs", "AstroPhotoSiril_autoghs",
    {"display_name": "自动广义双曲拉伸", "description": DESCRIPTION_ZH,
     "inputs": {
         "image_path": {"name": "待拉伸 · 文件路径", "tooltip": "连接一张单色或 RGB FITS 图像。"},
         **{key: {"name": name, "tooltip": HELP_ZH[key]} for key, name in (
             ("shadowsclip", "对称点偏移（σ）"), ("stretchamount", "拉伸强度 D"), ("b", "局部强度 B"),
             ("lp", "阴影保护 LP"), ("hp", "高光保护 HP"), ("linked", "联动 RGB 通道"))},
     }, "outputs": {"0": {"name": "拉伸结果 · 文件路径", "tooltip": "拉伸后 FITS 图像的路径。"}}},
    load_node,
    {"id": "autoghs", "title": "Automatic Generalized Hyperbolic Stretch", "title_zh": "自动广义双曲拉伸",
     "description": DESCRIPTION, "description_zh": DESCRIPTION_ZH, "usage": "", "requires": [],
     "search_aliases": ["autoghs", "Auto GHS", "自动广义双曲拉伸"]},
)
