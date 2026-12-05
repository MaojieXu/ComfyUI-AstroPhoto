"""Apply Siril's Gaussian blur to a single image."""

import math
from pathlib import Path
from sys import float_info

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote

DEFAULT_SIGMA = 1.0


def gaussian_command(sigma=DEFAULT_SIGMA):
    if type(sigma) not in (int, float) or not math.isfinite(sigma) or sigma <= 0:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Gaussian sigma must be positive and finite.")
    return f"gauss {sigma:.17g}"


def blur_image(runtime, software, image_path, scope_id, sigma, interrupted):
    command = gaussian_command(sigma)
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a blurred image.")
        output, _ = fits.inspect_fits(result)
        check_output(info, output)
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class GaussianBlurNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Gaussian Blur", category=COMMANDS["gauss"].category,
                description="Smooth a single image with a Gaussian filter.", search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To blur · File path", tooltip="Connect a monochrome or demosaiced RGB FITS image. Blurring raw CFA can mix pixels from different color filters."),
                        io.Float.Input("sigma", default=DEFAULT_SIGMA, min=5e-324, max=float_info.max, step=0.1, round=False, display_name="Blur σ (pixels)", tooltip="Control the Gaussian filter's standard deviation in pixels.\n\nIncrease it to smooth larger structures; decrease it to preserve finer details. Larger values generally suppress more high-frequency detail and can soften stars.\n\nThe value must be greater than zero. The AstroPhoto initial value is 1."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Blurred · File path", tooltip="Path of the Gaussian-blurred FITS image.")], hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, sigma=DEFAULT_SIGMA, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = blur_image(storage, cls.runtime.processing_bundle.software, image_path,
                                    cls.result_scope(astrophoto_result_scope, "gauss"), sigma, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return GaussianBlurNode


DEFINITION = NodeDefinition("gauss", "AstroPhotoSiril_gauss", {
    "display_name": "高斯模糊", "description": "使用高斯滤波平滑单张图像。",
    "inputs": {
        "image_path": {"name": "待模糊 · 文件路径", "tooltip": "连接单通道或已去马赛克的 RGB FITS 图像。直接模糊原始 CFA 可能混合不同滤色像素。"},
        "sigma": {"name": "模糊 σ（像素）", "tooltip": "控制高斯滤波的标准差，单位为像素。\n\n需要平滑更大结构时可提高；需要保留细节时可降低。数值越大通常抑制更多高频细节，也可能使星点变柔和。\n\n必须大于 0；AstroPhoto 初始值为 1。"},
    }, "outputs": {"0": {"name": "模糊结果 · 文件路径", "tooltip": "高斯模糊结果的 FITS 文件路径。"}},
}, load_node, {"id": "gauss", "title": "Gaussian Blur", "title_zh": "高斯模糊", "description": "Smooth a single image with a Gaussian filter.", "description_zh": "使用高斯滤波平滑单张图像。", "search_aliases": ["gauss", "Gaussian blur", "高斯模糊"]})
