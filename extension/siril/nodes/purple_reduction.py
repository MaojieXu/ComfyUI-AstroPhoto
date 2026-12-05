"""Reduce purple pixels in a single RGB image using Siril's global mode."""

import math
from pathlib import Path
from sys import float_info

from .._dependencies import errors, fits as frame_io, locations
from .auto_ghs import check_finite_image
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote


DEFAULT_BLUE = 0.14
DEFAULT_THRESHOLD = 0.0
DESCRIPTION = "Reduce purple pixels above a luminance threshold in a single RGB image; real purple objects can also be affected."
DESCRIPTION_ZH = "减弱单张 RGB 图像中高于亮度阈值的紫色像素；真实紫色天体也可能受影响。"
BLUE_HELP = (
    "Control the blue-channel adjustment for detected purple pixels.\n\n"
    "Decrease it to reduce the purple more strongly; this can also change real purple nebulae or galaxies. "
    "Increase it for a more conservative adjustment.\n\n"
    "At 1 or above Siril performs no correction. The AstroPhoto initial value is 0.14; "
    "Siril uses 1 when the parameter is omitted. This is not a simple retained-blue percentage."
)
BLUE_HELP_ZH = (
    "控制检测到的紫色像素的蓝通道调整。\n\n"
    "减小可更强地抑制紫色，也可能改变真实紫色星云或星系；增大可使调整更保守。\n\n"
    "Siril 在数值为 1 或更大时不执行修正。AstroPhoto 初始值为 0.14，"
    "Siril 省略该参数时使用 1。此值不是简单的蓝色保留百分比。"
)
THRESH_HELP = (
    "Control the minimum luminance for purple pixels to be adjusted.\n\n"
    "Increase it to restrict correction to brighter pixels; decrease it to include fainter pixels, "
    "which may also affect real purple detail.\n\n"
    "The correction applies across the whole image, not only to stars. Siril uses 0 when omitted."
)
THRESH_HELP_ZH = (
    "控制需要调整的紫色像素的最低亮度。\n\n"
    "增大可将修正限制在更亮的像素；减小可包含更暗的像素，但也可能影响真实紫色细节。\n\n"
    "修正作用于整张图像，不限于星点。Siril 省略该参数时使用 0。"
)


def purple_command(*, blue=DEFAULT_BLUE, threshold=DEFAULT_THRESHOLD):
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in (blue, threshold)):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Purple reduction values must be finite numbers.")
    # Siril 1.4.5 parses -mod rather than the advertised -blue option.
    return f"unpurple -mod={blue:.17g} -thresh={threshold:.17g}"


def check_input(info):
    if info.channels != 3:
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Purple reduction requires an RGB image.")


def reduce_purple(runtime, software, image_path, scope_id, interrupted, **values):
    command = purple_command(**values)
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
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Purple reduction produced non-finite pixels.") from exc
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class PurpleReductionNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id, display_name="Purple Fringe Reduction", category=COMMANDS["unpurple"].category,
                description=DESCRIPTION, search_aliases=["unpurple", "purple fringing", "紫边抑制"],
                inputs=[
                    ImagePath.Input("image_path", display_name="To process · File path", tooltip="Connect one demosaiced RGB FITS image."),
                    io.Float.Input("blue", default=DEFAULT_BLUE, min=-float_info.max, max=float_info.max,
                                   step=0.01, round=False, display_name="Blue coefficient", tooltip=BLUE_HELP),
                    io.Float.Input("threshold", default=DEFAULT_THRESHOLD, min=-float_info.max, max=float_info.max,
                                   step=0.01, round=False, display_name="Minimum luminance", tooltip=THRESH_HELP),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="output_path", display_name="Processed · File path", tooltip="Path of the processed RGB FITS image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True,
            )

        @classmethod
        def execute(cls, image_path, blue=DEFAULT_BLUE, threshold=DEFAULT_THRESHOLD, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = reduce_purple(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "purple-reduction"),
                    throw_exception_if_processing_interrupted, blue=blue, threshold=threshold)
            return cls.path_output(result)

    return PurpleReductionNode


DEFINITION = NodeDefinition(
    "unpurple", "AstroPhotoSiril_unpurple",
    {"display_name": "紫边抑制", "description": DESCRIPTION_ZH,
     "inputs": {
         "image_path": {"name": "待处理 · 文件路径", "tooltip": "连接一张已去马赛克的 RGB FITS 图像。"},
         "blue": {"name": "蓝色系数", "tooltip": BLUE_HELP_ZH},
         "threshold": {"name": "最低亮度阈值", "tooltip": THRESH_HELP_ZH},
     }, "outputs": {"0": {"name": "处理结果 · 文件路径", "tooltip": "处理后的 RGB FITS 图像路径。"}}},
    load_node,
    {"id": "unpurple", "title": "Purple Fringe Reduction", "title_zh": "紫边抑制", "description": DESCRIPTION,
     "description_zh": DESCRIPTION_ZH, "usage": "", "requires": [], "search_aliases": ["unpurple", "purple fringing", "紫边抑制"]},
)
