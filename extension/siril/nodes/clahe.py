"""Enhance local image contrast using Siril's CLAHE operation."""

import math
from pathlib import Path
from sys import float_info

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote

DEFAULT_CLIP = 2.0
DEFAULT_GRID = 8


def clahe_command(clip=DEFAULT_CLIP, grid=DEFAULT_GRID):
    if (type(clip) not in (int, float) or not math.isfinite(clip) or clip <= 0
            or type(grid) is not int or not 0 < grid <= 2147483647):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Clip limit and grid count must be positive")
    return f"clahe {clip:.17g} {grid}"


def clahe_image(runtime, software, image_path, scope_id, clip, grid, interrupted):
    command = clahe_command(clip, grid)
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a CLAHE image")
        output_info, _ = fits.inspect_fits(result)
        check_output(info, output_info)
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class LocalContrastNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Local Contrast Enhancement", category=COMMANDS["clahe"].category,
                description="Enhance local contrast with CLAHE. Processing quantizes intermediate values and may clip out-of-range data.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To enhance · File path", tooltip="Connect a monochrome or demosaiced RGB FITS image."),
                    io.Float.Input("clip_limit", default=DEFAULT_CLIP, min=5e-324, max=float_info.max, step=0.1, round=False,
                        display_name="Contrast limit", tooltip="Control the limit on local contrast enhancement.\n\nIncrease if local details remain faint; decrease if noise or texture is exaggerated. Smaller values generally restrain enhancement; larger values permit stronger enhancement and can also amplify noise.\n\nMust be greater than zero. 2 is the Siril GUI and AstroPhoto initial value."),
                    io.Int.Input("grid_size", default=DEFAULT_GRID, min=1, max=2147483647, display_name="Grid divisions",
                        tooltip="Set the number of histogram grid regions along each image dimension.\n\nIncrease to use smaller, more local regions; decrease for larger regions. More regions can emphasize small structures and noise. A grid finer than the image can give poor results.\n\nMust be a positive integer. 8 is the Siril GUI and AstroPhoto initial value."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Enhanced · File path", tooltip="Path of the locally enhanced image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, clip_limit=DEFAULT_CLIP, grid_size=DEFAULT_GRID, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            scope = cls.result_scope(astrophoto_result_scope, "clahe")
            with storage.formal_processing:
                result = clahe_image(storage, cls.runtime.processing_bundle.software, image_path, scope,
                                     clip_limit, grid_size, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return LocalContrastNode


DEFINITION = NodeDefinition("clahe", "AstroPhotoSiril_clahe", {
    "display_name": "局部对比度增强", "description": "通过 CLAHE 增强局部对比度。处理中间值会量化，超范围数据可能被截断。",
    "inputs": {"image_path": {"name": "待增强 · 文件路径", "tooltip": "连接单通道或已去马赛克的 RGB FITS 图像。"},
        "clip_limit": {"name": "对比度限制", "tooltip": "控制局部对比度增强的限制程度。\n\n局部细节仍不明显时可尝试提高；噪声或纹理过于突出时可尝试降低。数值较小通常限制增强，较大时允许更强增强，也可能放大噪声。\n\n必须大于 0；2 是 Siril 界面和 AstroPhoto 的初始值。"},
        "grid_size": {"name": "网格分块数", "tooltip": "控制图像每个方向的直方图网格分块数量。\n\n需要更局部的效果时可尝试提高；需要更大范围的效果时可尝试降低。分块越多，区域越小，可能更突出细节和噪声；网格细于图像时结果可能退化。\n\n必须为正整数；8 是 Siril 界面和 AstroPhoto 的初始值。"}},
    "outputs": {"0": {"name": "增强结果 · 文件路径", "tooltip": "局部对比度增强结果的文件路径。"}},
}, load_node, {"id": "clahe", "title": "Local Contrast Enhancement", "title_zh": "局部对比度增强", "description": "Enhance local contrast using CLAHE.", "description_zh": "使用 CLAHE 增强局部对比度。", "search_aliases": ["clahe", "local contrast", "局部对比度增强"]})
