"""Limit overrange float pixels using Siril's clipping or rescaling modes."""

from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote

MODES = {"clip": "-clip", "positive": "-posrescale", "rescale": "-rescale"}


def limit_command(mode="clip"):
    if mode not in MODES:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Choose a pixel limiting method.")
    return f"limit {MODES[mode]}"


def limit_image(runtime, software, image_path, scope_id, mode, interrupted):
    command = limit_command(mode)
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        output = work / "result.fit"
        output_info, _ = fits.inspect_fits(output)
        check_output(info, output_info)
        return publish_frame(scope, work, output, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class PixelLimitsNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Limit Pixel Range", category=COMMANDS["limit"].category,
                description="Bring overrange floating-point pixels into the 0–1 range.", search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To limit · File path", tooltip="Connect a FITS image. Siril leaves integer images unchanged."),
                        io.Combo.Input("mode", options=list(MODES), default="clip", display_name="Limit method", tooltip="Choose how to bring floating-point pixels into 0–1.\n\nClip: clamp out-of-range pixels; in-range pixels stay unchanged.\nPositive rescale: clip negatives and scale positives only if the maximum exceeds 1.\nRescale: shift a negative minimum to 0, then scale if the maximum exceeds 1.\n\nExtreme pixels can dominate rescaling. Integer images are unchanged."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Limited · File path", tooltip="Path of the range-limited FITS image.")], hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, mode="clip", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = limit_image(storage, cls.runtime.processing_bundle.software, image_path,
                                     cls.result_scope(astrophoto_result_scope, "limit"), mode, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return PixelLimitsNode


DEFINITION = NodeDefinition("limit", "AstroPhotoSiril_limit", {
    "display_name": "像素范围限制", "description": "将浮点图像的超范围像素限制在 0–1。",
    "inputs": {"image_path": {"name": "待限制 · 文件路径", "tooltip": "连接 FITS 图像。Siril 不改变整数图像的像素值。"},
               "mode": {"name": "限制方式", "tooltip": "选择将浮点像素限制到 0–1 的方式。\n\n裁切：截断超范围像素，范围内数值不变。\n正值缩放：负数裁为 0，最大值超过 1 时按相同比例缩放正数。\n整体缩放：先将负的最小值平移至 0，最大值超过 1 时再整体缩放。\n\n极端像素可能主导缩放结果；整数图像不变。"}},
    "outputs": {"0": {"name": "限制结果 · 文件路径", "tooltip": "限制像素范围后的 FITS 图像路径。"}},
}, load_node, {"id": "limit", "title": "Limit Pixel Range", "title_zh": "像素范围限制", "description": "Bring overrange float pixels into the 0–1 range.", "description_zh": "将浮点图像的超范围像素限制在 0–1。", "search_aliases": ["limit", "pixel range", "像素范围限制"]})
