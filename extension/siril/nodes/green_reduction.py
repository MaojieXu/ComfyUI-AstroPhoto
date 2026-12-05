"""Reduce green cast in an RGB image using Siril SCNR."""

import math

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote

METHODS = ("average_neutral", "maximum_neutral", "maximum_mask", "additive_mask")
DEFAULT_METHOD = METHODS[0]
DEFAULT_AMOUNT = 1.0
DEFAULT_PRESERVE = True
# Siril 1.4.5 SCNR reads its absent GUI preview backup in headless scripts.
SCNR_DIAGNOSTICS = ("error: no suitable data in src fits",)


def green_reduction_command(method=DEFAULT_METHOD, amount=DEFAULT_AMOUNT, preserve=DEFAULT_PRESERVE):
    if method not in METHODS or type(preserve) is not bool:
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS")
    args = ["rmgreen"]
    if not preserve:
        args.append("-nopreserve")
    index = METHODS.index(method)
    args.append(str(index))
    if index >= 2:
        if type(amount) not in (int, float) or not math.isfinite(amount) or not 0 <= amount <= 1:
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS")
        args.append(format(amount, ".17g"))
    return " ".join(args)


def green_reduction_image(runtime, software, image_path, scope, method, amount, preserve, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    if info.channels != 3:
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Green reduction requires an RGB image")
    command = green_reduction_command(method, amount, preserve)
    cli, checkpoint = script_target(runtime, software, interrupted)
    result_scope = runtime.node_results.for_scope(scope)
    with prepare_result(result_scope) as work:
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint,
                   timeout=3600, expected_diagnostics=SCNR_DIAGNOSTICS)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a green reduction result")
        output_info, _ = fits.inspect_fits(result)
        check_output(info, output_info)
        return publish_frame(result_scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilGreenReductionNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="Green Cast Reduction", category=COMMANDS["rmgreen"].category,
                description="Reduce excess green in a single RGB image using SCNR.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[
                    ImagePath.Input("image_path", display_name="To process · File path", tooltip="Connect a demosaiced RGB image to reduce green cast."),
                    io.Combo.Input("method", options=list(METHODS), default=DEFAULT_METHOD, display_name="Reduction method",
                        tooltip="Choose how green is reduced.\n\nAverage neutral: limit green by the red and blue average.\nMaximum neutral: limit green by the larger of red and blue; usually less restrictive.\nMaximum mask: use a maximum-based mask and adjustable strength.\nAdditive mask: use a sum-based mask and adjustable strength."),
                    io.Float.Input("amount", default=DEFAULT_AMOUNT, min=0, max=1, step=0.01, display_name="Strength",
                        tooltip="Control the strength of mask-based green reduction.\n\nIncrease when excess green remains; decrease if colors change too much. Smaller values generally reduce less green, while larger values reduce more.\n\nAvailable only for Maximum mask and Additive mask. 1 is the AstroPhoto initial value."),
                    io.Boolean.Input("preserve", default=DEFAULT_PRESERVE, display_name="Preserve lightness",
                        tooltip="Control whether lightness is preserved during green reduction.\n\nOn: attempt to preserve lightness; color conversion may clip bright values.\nOff: apply the reduction without lightness preservation."),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="output_path", display_name="Processed · File path", tooltip="Path of the image after green cast reduction.")],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path, method=DEFAULT_METHOD, amount=DEFAULT_AMOUNT, preserve=DEFAULT_PRESERVE, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = green_reduction_image(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "rmgreen"), method, amount, preserve, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return SirilGreenReductionNode


DEFINITION = NodeDefinition(
    "rmgreen", "AstroPhotoSiril_rmgreen",
    {"display_name": "绿色偏色抑制", "description": "使用 SCNR 减弱单张 RGB 图像中的绿色偏色。",
     "inputs": {
         "image_path": {"name": "待处理 · 文件路径", "tooltip": "连接已经去马赛克的 RGB 图像，用于抑制绿色偏色。"},
         "method": {"name": "抑制方法", "tooltip": "选择绿色抑制的计算方式。\n\n平均中和：以红、蓝通道平均值限制绿色。\n最大值中和：以红、蓝通道较大值限制绿色，通常较宽松。\n最大值蒙版：使用最大值蒙版，可调整强度。\n相加蒙版：使用相加蒙版，可调整强度。"},
         "amount": {"name": "抑制强度", "tooltip": "控制蒙版方法的绿色抑制强度。\n\n绿色残留较多时可尝试提高；颜色变化过度时可尝试降低。数值较小通常抑制较弱，较大时抑制较强。\n\n仅最大值蒙版和相加蒙版可用；1 是 AstroPhoto 初始值。"},
         "preserve": {"name": "保持亮度", "tooltip": "控制绿色抑制时是否保持亮度。\n\n开启：尝试保持亮度；颜色空间转换可能截断亮部数值。\n关闭：不进行亮度保护。"}},
     "outputs": {"0": {"name": "处理结果 · 文件路径", "tooltip": "绿色偏色抑制后图像的文件路径。"}}},
    load_node,
    {"id": "rmgreen", "title": "Green Cast Reduction", "title_zh": "绿色偏色抑制",
     "description": "Reduce excess green in a single RGB image using SCNR.", "description_zh": "使用 SCNR 减弱单张 RGB 图像中的绿色偏色。",
     "search_aliases": ["rmgreen", "SCNR", "绿色偏色抑制"]},
)
