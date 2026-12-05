"""Larson–Sekanina radial gradient around an image-space center."""

import math
import shutil
from pathlib import Path
from sys import float_info

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote
from ..stretch_common import check_finite


def gradient_command(x=0., y=0., radial=1., angle=1.):
    values = (x, y, radial, angle)
    try:
        valid = all(type(value) in (int, float) and math.isfinite(value) for value in values)
    except OverflowError:
        valid = False
    if not valid:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Gradient values must be finite numbers")
    return "rgradient " + " ".join(format(value, ".17g") for value in values)


def gradient_operations(source, original, work, x, y, radial, angle, checkpoint):
    """Build identical commands for formal processing and preview."""
    command = gradient_command(x, y, radial, angle)
    if original.bitpix == 8:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Siril does not support 8-bit images for radial gradient")
    if x >= original.width or y >= original.height:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "The center must be below the image width and height")
    commands = []
    if dict(original.metadata).get("ROWORDER", "").strip().upper() == "TOP-DOWN":
        checkpoint()
        staged = work / "input.fit"
        shutil.copyfile(source, staged)
        commands.append(f"mirrorx_single {quote(staged.as_posix())}")
        source = staged
    return (*commands, f"load {quote(source.as_posix())}", command, "save result")


def gradient_image(runtime, software, image_path, scope_id, x, y, radial, angle, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        commands = gradient_operations(source, original, work, x, y, radial, angle, checkpoint)
        run_script(cli, work, work, commands, checkpoint, timeout=3600)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Siril did not produce a radial gradient image")
        output, _ = fits.inspect_fits(result)
        check_output(original, output)
        check_finite(result)
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class RadialGradientNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Comet Radial Gradient", category=COMMANDS["rgradient"].category,
                description="Apply the Larson–Sekanina filter around a target center to reveal radial structure. The result does not preserve original photometry.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To analyze · File path", tooltip="Connect a monochrome or RGB FITS image with at least 16-bit depth."),
                    io.Float.Input("x", default=0., min=-float_info.max, max=float_info.max, step=.1, round=False, display_name="Center X (px)", tooltip="Set the target center's horizontal coordinate, measured from the image's upper-left corner.\n\nAdjust it to align with the comet nucleus or other target center. The X coordinate must be smaller than the image width. 0 is the AstroPhoto initial value."),
                    io.Float.Input("y", default=0., min=-float_info.max, max=float_info.max, step=.1, round=False, display_name="Center Y (px)", tooltip="Set the target center's vertical coordinate, measured downward from the image's upper-left corner.\n\nAdjust it to align with the comet nucleus or other target center. The Y coordinate must be smaller than the image height. 0 is the AstroPhoto initial value."),
                    io.Float.Input("radial", default=1., min=-float_info.max, max=float_info.max, step=.1, round=False, display_name="Radial shift (px)", tooltip="Control radial displacement around the selected center.\n\nAdjust to reveal structures at different scales. Larger shifts may emphasize broader structure but can produce artifacts; smaller shifts act more locally. 1 pixel is the AstroPhoto initial value."),
                    io.Float.Input("angle", default=1., min=-float_info.max, max=float_info.max, step=.1, round=False, display_name="Rotational shift (°)", tooltip="Control the angular displacement around the selected center.\n\nAdjust to examine structures at different angular scales. Larger shifts can emphasize broader features but may produce artifacts. 1 degree is the AstroPhoto initial value."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Gradient result · File path", tooltip="Path of the Larson–Sekanina filtered FITS image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, x=0., y=0., radial=1., angle=1., astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = gradient_image(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "rgradient"), x, y, radial, angle,
                    throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return RadialGradientNode


DEFINITION = NodeDefinition("rgradient", "AstroPhotoSiril_rgradient", {
    "display_name": "彗发径向梯度", "description": "围绕目标中心应用 Larson–Sekanina 滤波以观察径向结构；结果不保留原始光度。",
    "inputs": {"image_path": {"name": "待分析 · 文件路径", "tooltip": "连接至少为 16 位的单通道或 RGB FITS 图像。"},
        "x": {"name": "中心 X（像素）", "tooltip": "设置目标中心的水平坐标，以图像左上角为原点。\n\n调整至彗核或其他目标中心。X 必须小于图像宽度；0 是 AstroPhoto 初始值。"},
        "y": {"name": "中心 Y（像素）", "tooltip": "设置目标中心的垂直坐标，从图像左上角向下计数。\n\n调整至彗核或其他目标中心。Y 必须小于图像高度；0 是 AstroPhoto 初始值。"},
        "radial": {"name": "径向位移（像素）", "tooltip": "控制相对中心的径向位移。\n\n可调整以观察不同尺度的结构。位移较大可能突出更大范围结构，但也可能产生伪影；位移较小时作用更局部。1 像素是 AstroPhoto 初始值。"},
        "angle": {"name": "旋转位移（°）", "tooltip": "控制围绕中心的角度位移。\n\n可调整以观察不同角尺度的结构。位移较大可能突出更宽的结构，但也可能产生伪影。1° 是 AstroPhoto 初始值。"}},
    "outputs": {"0": {"name": "梯度结果 · 文件路径", "tooltip": "Larson–Sekanina 滤波后的 FITS 文件路径。"}},
}, load_node, {"id": "rgradient", "title": "Comet Radial Gradient", "title_zh": "彗发径向梯度",
               "description": "Reveal radial structure using Larson–Sekanina filtering.", "description_zh": "使用 Larson–Sekanina 滤波观察径向结构。",
               "search_aliases": ["rgradient", "Larson Sekanina", "彗发径向梯度"]})
