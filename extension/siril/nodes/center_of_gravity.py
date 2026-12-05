"""Measure the thresholded bright-region center using Siril's cdg command."""

import math
import re
import shutil
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote

_COORDINATES = re.compile(r"(?m)^(?:log: )?Center of gravity coordinates are \(([+-]?\d+\.\d{3}), ([+-]?\d+\.\d{3})\)\s*$")


def parse_center(log, width, height):
    matches = _COORDINATES.findall(log)
    if len(matches) != 1:
        raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not return exactly one valid center")
    x, y = (float(value) - .5 for value in matches[0])
    if not (math.isfinite(x) and math.isfinite(y) and 0 <= x < width and 0 <= y < height):
        raise errors.StorageError("SIRIL_RUN_FAILED", "Siril returned an invalid center")
    return x, y


def measure_center(runtime, software, image_path, scope_id, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        commands = []
        if dict(original.metadata).get("ROWORDER", "").strip().upper() == "TOP-DOWN":
            checkpoint()
            staged = work / "input.fit"
            shutil.copyfile(source, staged)
            commands.append(f"mirrorx_single {quote(staged.as_posix())}")
            source = staged
        commands.extend((f"load {quote(source.as_posix())}", "cdg"))
        log = run_script(cli, work, work, commands, checkpoint, timeout=3600)
        center = parse_center(log, original.width, original.height)
        checkpoint()
        return center


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class CenterOfGravityNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Image Bright-region Center", category=COMMANDS["cdg"].category,
                description="Measure the unweighted center of thresholded bright pixels. RGB images use the first channel; the CLI reports coordinates to 0.001 pixel.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To measure · File path", tooltip="Connect a FITS image. At least 50 bright pixels passing the neighbor test are needed; RGB uses the first channel."), cls.scope_input()],
                outputs=[io.Float.Output(id="x", display_name="Center X (px)", tooltip="Horizontal pixel-center coordinate from the image's upper-left corner."),
                         io.Float.Output(id="y", display_name="Center Y (px)", tooltip="Vertical pixel-center coordinate downward from the image's upper-left corner.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                x, y = measure_center(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "cdg"), throw_exception_if_processing_interrupted)
            return io.NodeOutput(x, y)

    return CenterOfGravityNode


DEFINITION = NodeDefinition("cdg", "AstroPhotoSiril_cdg", {
    "display_name": "图像重心测量", "description": "测量符合亮度阈值的区域的等权中心；RGB 使用第一通道，CLI 坐标精度为 0.001 像素。",
    "inputs": {"image_path": {"name": "待测量 · 文件路径", "tooltip": "连接 FITS 图像。至少需要 50 个通过亮度及邻域条件的像素；RGB 使用第一通道。"}},
    "outputs": {"0": {"name": "中心 X（像素）", "tooltip": "以图像左上角为原点的水平像素中心坐标。"},
                "1": {"name": "中心 Y（像素）", "tooltip": "以图像左上角为原点、向下增加的垂直像素中心坐标。"}},
}, load_node, {"id": "cdg", "title": "Image Bright-region Center", "title_zh": "图像重心测量",
               "description": "Measure the center of thresholded bright pixels.", "description_zh": "测量符合亮度阈值的亮区域中心。",
               "search_aliases": ["cdg", "center of gravity", "图像重心测量"]})
