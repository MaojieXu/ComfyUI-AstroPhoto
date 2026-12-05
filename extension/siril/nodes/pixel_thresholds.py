"""Clamp one or both pixel thresholds using Siril's ADU-based commands."""

from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote


def threshold_command(mode, low, high, info):
    if mode not in ("lower", "upper", "both"):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Choose a threshold mode.")
    maximum = 255 if info.bitpix == 8 else 65535
    def valid(value):
        return type(value) is int and 0 <= value <= maximum
    if mode in ("lower", "both") and not valid(low) or mode in ("upper", "both") and not valid(high):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Threshold is outside the input image's ADU range.")
    if mode == "lower":
        return f"threshlo {low}"
    if mode == "upper":
        return f"threshhi {high}"
    if low >= high:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "The lower threshold must be below the upper threshold.")
    return f"thresh {low} {high}"


def threshold_image(runtime, software, image_path, scope_id, mode, low, high, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    command = threshold_command(mode, low, high, info)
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

    class PixelThresholdsNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Pixel Thresholds", category=COMMANDS["thresh"].category,
                description="Clamp pixels below a lower threshold, above an upper threshold, or both.", search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To threshold · File path", tooltip="Connect one FITS image."),
                        io.Combo.Input("mode", options=["lower", "upper", "both"], default="lower", display_name="Threshold mode", tooltip="Choose which pixel values to clamp.\n\nLower: replace values below the lower threshold.\nUpper: replace values above the upper threshold.\nBoth: apply both thresholds."),
                        io.Int.Input("low", default=0, min=0, max=65535, display_name="Lower threshold (ADU)", tooltip="Set the minimum permitted pixel value.\n\nIncrease to raise darker pixels; decrease to retain more shadow information. A high threshold can discard dark detail.\n\nOnly used in Lower or Both mode. 8-bit input accepts 0–255; other inputs accept 0–65535. For floats the threshold is divided by 65535."),
                        io.Int.Input("high", default=65535, min=0, max=65535, display_name="Upper threshold (ADU)", tooltip="Set the maximum permitted pixel value.\n\nDecrease to clamp more highlights; increase to preserve more bright detail. A low threshold can discard highlight detail.\n\nOnly used in Upper or Both mode. 8-bit input accepts 0–255; other inputs accept 0–65535. For floats the threshold is divided by 65535."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Thresholded · File path", tooltip="Path of the thresholded FITS image.")], hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, mode="lower", low=0, high=65535, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = threshold_image(storage, cls.runtime.processing_bundle.software, image_path,
                                         cls.result_scope(astrophoto_result_scope, "thresh"), mode, low, high, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return PixelThresholdsNode


DEFINITION = NodeDefinition("thresh", "AstroPhotoSiril_thresh", {
    "display_name": "像素上下限", "description": "将低于下限或高于上限的像素钳制到对应边界。",
    "inputs": {"image_path": {"name": "待限制 · 文件路径", "tooltip": "连接单张 FITS 图像。"},
               "mode": {"name": "阈值模式", "tooltip": "选择要限制的像素范围。\n\n仅下限：将低于下限的像素设为下限。\n仅上限：将高于上限的像素设为上限。\n双侧：同时应用上下限。"},
               "low": {"name": "下限（ADU）", "tooltip": "设置允许的最低像素值。\n\n提高可抬高更多暗部像素；降低可保留更多暗部信息。过高的下限可能丢失暗部细节。\n\n仅下限或双侧模式使用。8 位输入接受 0–255，其他输入接受 0–65535；浮点图像的阈值为该整数除以 65535。"},
               "high": {"name": "上限（ADU）", "tooltip": "设置允许的最高像素值。\n\n降低可限制更多亮部像素；提高可保留更多亮部信息。过低的上限可能丢失亮部细节。\n\n仅上限或双侧模式使用。8 位输入接受 0–255，其他输入接受 0–65535；浮点图像的阈值为该整数除以 65535。"}},
    "outputs": {"0": {"name": "限制结果 · 文件路径", "tooltip": "应用像素上下限后的 FITS 图像路径。"}},
}, load_node, {"id": "thresh", "title": "Pixel Thresholds", "title_zh": "像素上下限", "description": "Clamp pixels to lower or upper thresholds.", "description_zh": "将像素钳制到指定上下限。", "search_aliases": ["thresh", "threshlo", "threshhi", "像素上下限"]})
