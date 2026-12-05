"""Apply Siril's unsharp mask to one image."""

import math
from pathlib import Path
from sys import float_info

from .._dependencies import errors, fits as frame_io, locations
from .auto_ghs import check_finite_image
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote


DESCRIPTION = "Enhance local detail with a Gaussian unsharp mask."
DESCRIPTION_ZH = "使用高斯非锐化掩模增强局部细节。"
SIGMA_HELP = ("Control the Gaussian blur scale in pixels.\n\nDecrease it to emphasize finer edges; "
              "increase it to affect broader structures, which may produce larger halos.\n\n"
              "Siril requires a value greater than 0. The AstroPhoto initial value is 1.")
SIGMA_HELP_ZH = ("控制高斯模糊的空间尺度，单位为像素。\n\n减小可强调更细的边缘；增大会影响更宽的结构，也可能产生更大的光晕。"
                 "\n\nSiril 要求数值大于 0。AstroPhoto 初始值为 1。")
AMOUNT_HELP = ("Control how strongly the blurred image is blended with the input.\n\n"
               "A larger positive value emphasizes edges more strongly but may amplify noise and halos. "
               "Negative values produce a different blend.\n\n"
               "In Siril 1.4.5, exactly 0 produces a Gaussian blur rather than leaving the image unchanged; "
               "-1 also produces a Gaussian blur. Floating-point results may lie outside 0–1. "
               "The AstroPhoto initial value is 0.5.")
AMOUNT_HELP_ZH = ("控制模糊图像与输入图像的混合强度。\n\n正值越大，边缘增强越明显，但也可能放大噪声和光晕；负值产生不同的混合效果。"
                  "\n\n在 Siril 1.4.5 中，恰好为 0 时会输出高斯模糊，而不是保持原图；-1 也会产生高斯模糊。"
                  "浮点结果可能超出 0–1。AstroPhoto 初始值为 0.5。")


def unsharp_command(*, sigma=1.0, amount=0.5):
    if (any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in (sigma, amount))
            or sigma <= 0):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Gaussian scale must be positive and values must be finite.")
    return f"unsharp {sigma:.17g} {amount:.17g}"


def check_input(info):
    if info.channels not in (1, 3):
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect a monochrome or RGB image.")


def sharpen(runtime, software, image_path, scope_id, interrupted, **values):
    command = unsharp_command(**values)
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = frame_io.inspect_fits(source)
    check_input(info)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        output, _ = frame_io.inspect_fits(result)
        check_output(info, output)
        try:
            check_finite_image(result)
        except errors.StorageError as exc:
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Unsharp masking produced non-finite pixels.") from exc
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class UnsharpNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Unsharp Mask", category=COMMANDS["unsharp"].category,
                description=DESCRIPTION, search_aliases=["unsharp", "unsharp mask", "非锐化掩模"],
                inputs=[ImagePath.Input("image_path", display_name="To sharpen · File path", tooltip="Connect a monochrome or RGB FITS image."),
                        io.Float.Input("sigma", default=1.0, min=0.0, max=float_info.max, step=0.01, round=False,
                                       display_name="Gaussian scale σ (px)", tooltip=SIGMA_HELP),
                        io.Float.Input("amount", default=0.5, min=-float_info.max, max=float_info.max, step=0.01,
                                       round=False, display_name="Enhancement amount", tooltip=AMOUNT_HELP), cls.scope_input()],
                outputs=[ImagePath.Output(id="output_path", display_name="Sharpened · File path", tooltip="Path of the processed FITS image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, sigma=1.0, amount=0.5, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = sharpen(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "unsharp"),
                    throw_exception_if_processing_interrupted, sigma=sigma, amount=amount)
            return cls.path_output(result)

    return UnsharpNode


DEFINITION = NodeDefinition("unsharp", "AstroPhotoSiril_unsharp", {
    "display_name": "非锐化掩模", "description": DESCRIPTION_ZH,
    "inputs": {"image_path": {"name": "待锐化 · 文件路径", "tooltip": "连接一张单色或 RGB FITS 图像。"},
               "sigma": {"name": "高斯尺度 σ（像素）", "tooltip": SIGMA_HELP_ZH},
               "amount": {"name": "增强系数", "tooltip": AMOUNT_HELP_ZH}},
    "outputs": {"0": {"name": "锐化结果 · 文件路径", "tooltip": "处理后的 FITS 图像路径。"}},
}, load_node, {"id": "unsharp", "title": "Unsharp Mask", "title_zh": "非锐化掩模", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "usage": "", "requires": [], "search_aliases": ["unsharp", "unsharp mask", "非锐化掩模"]})
