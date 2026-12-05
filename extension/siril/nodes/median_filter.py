"""Apply Siril's single-image median filter."""

import math
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote

SIZES = ("3", "5", "7", "9", "11", "13", "15")
DEFAULT_SIZE = "3"
DEFAULT_AMOUNT = 1.0
EXPECTED_DIAGNOSTICS = ("error: no suitable data in src fits",)


def median_command(size=DEFAULT_SIZE, amount=DEFAULT_AMOUNT):
    if size not in SIZES or type(amount) not in (int, float) or not math.isfinite(amount) or not 0 <= amount <= 1:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Median kernel must be odd from 3 to 15 and strength must be from 0 to 1.")
    return f"fmedian {size} {amount:.17g}"


def median_image(runtime, software, image_path, scope_id, size, amount, interrupted):
    command = median_command(size, amount)
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        log = run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint,
                         timeout=3600, expected_diagnostics=EXPECTED_DIAGNOSTICS)
        if "Median filter applied" not in log:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not confirm that the median filter finished.")
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a filtered image.")
        output, _ = fits.inspect_fits(result)
        check_output(info, output)
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class MedianFilterNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Median Filter", category=COMMANDS["fmedian"].category,
                description="Reduce isolated noise by blending each image channel with a median-filtered result.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To filter · File path", tooltip="Connect a monochrome or demosaiced RGB FITS image. Filtering raw CFA can mix pixels from different color filters."),
                        io.Combo.Input("size", options=list(SIZES), default=DEFAULT_SIZE, display_name="Kernel size (pixels)", tooltip="Choose the width and height of the square median neighborhood.\n\nIncrease it to suppress larger isolated structures; decrease it to retain smaller details. Larger kernels can remove stars or blur fine details.\n\nSiril accepts odd sizes from 3 to 15. The initial value is 3."),
                        io.Float.Input("amount", default=DEFAULT_AMOUNT, min=0.0, max=1.0, step=0.01, display_name="Filter strength", tooltip="Control how much median-filtered data is blended into the original.\n\nIncrease it if isolated noise remains; decrease it if stars or details are suppressed. Larger values apply more filtering.\n\n0 keeps the original; 1 applies the full median result. The initial value is 1."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Filtered · File path", tooltip="Path of the median-filtered FITS image.")], hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, size=DEFAULT_SIZE, amount=DEFAULT_AMOUNT, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = median_image(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "fmedian"), size, amount, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return MedianFilterNode


DEFINITION = NodeDefinition("fmedian", "AstroPhotoSiril_fmedian", {
    "display_name": "中值滤波", "description": "将原图与中值滤波结果混合，减弱孤立噪点。",
    "inputs": {
        "image_path": {"name": "待滤波 · 文件路径", "tooltip": "连接单通道或已去马赛克的 RGB FITS 图像。直接处理原始 CFA 可能混合不同滤色像素。"},
        "size": {"name": "滤波核大小（像素）", "tooltip": "选择方形中值邻域的宽度和高度。\n\n需要抑制较大的孤立结构时可增大；需要保留小细节时可减小。较大的核可能去除星点或模糊细节。\n\nSiril 支持 3 至 15 的奇数；初始值为 3。"},
        "amount": {"name": "滤波强度", "tooltip": "控制中值滤波结果与原图的混合比例。\n\n孤立噪点仍明显时可提高；星点或细节被压制时可降低。数值越大，滤波作用越强。\n\n0 保留原图，1 完全使用中值滤波结果；初始值为 1。"},
    }, "outputs": {"0": {"name": "滤波结果 · 文件路径", "tooltip": "中值滤波结果的 FITS 文件路径。"}},
}, load_node, {"id": "fmedian", "title": "Median Filter", "title_zh": "中值滤波", "description": "Reduce isolated noise with a median filter.", "description_zh": "使用中值滤波减弱孤立噪点。", "search_aliases": ["fmedian", "median filter", "中值滤波"]})
