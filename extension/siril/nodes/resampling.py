"""Resize one FITS image or a folder using Siril's native sequence command."""

import math
from pathlib import Path
from sys import float_info

from .._dependencies import errors, fits, locations
from .cropping import crop_frames
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote

MODES = ("scale", "width", "height", "maxdim")
INTERPOLATIONS = ("nearest", "linear", "cubic", "lanczos4", "area")


def resample_command(mode="scale", scale=0.5, size=1024, interpolation="lanczos4", clamp=True, *, batch=False):
    if mode not in MODES or interpolation not in INTERPOLATIONS or type(clamp) is not bool:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    if batch and mode != "scale":
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Batch resizing supports scale only")
    if mode == "scale":
        if type(scale) not in (int, float) or not math.isfinite(scale) or (scale < 0.1 if batch else scale <= 0.2) or (not batch and scale > 5) or (abs(scale - 1) < 1e-10 if batch else scale == 1):
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid scale or scale produces no change")
        value = f"-scale={scale:.17g}" if batch else f"{scale:.17g}"
    else:
        if type(size) is not int or size <= 0:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Target size must be positive")
        value = f"-{mode}={size}"
    args = ["seqresample source_" if batch else "resample", value, f"-interp={interpolation}"]
    if not batch and not clamp and interpolation in {"cubic", "lanczos4"}:
        args.append("-noclamp")
    if batch:
        args.append("-prefix=resized_")
    return " ".join(args)


def resize_batch(runtime, software, folder, scope_id, scale, interpolation, interrupted):
    command = resample_command(scale=scale, interpolation=interpolation, batch=True)
    files = crop_frames(folder)
    from ..batch import process_batch

    def expected_size(info):
        return int(info.width * scale), int(info.height * scale)

    def prepare_frame(_path, info):
        if min(expected_size(info)) < 1:
            raise errors.StorageError("SIRIL_FRAME_INVALID", "The scaled frame dimensions must be positive")
        return ()

    def validate_output(info, output):
        if (output.width, output.height) != expected_size(info):
            raise errors.StorageError("SIRIL_FRAME_INVALID", "Unexpected output dimensions")

    (output,), report = process_batch(
        runtime, software, folder, scope_id, interrupted, command, (("folder_result", "resized_"),),
        frames=files, prepare_frame=prepare_frame, validate_output=validate_output, sequence_name="source_",
        group_key=lambda _, info: (info.width, info.height, info.channels),
    )
    return output, report


def resize_single(runtime, software, image_path, scope_id, mode, scale, size, interpolation, clamp, interrupted):
    command = resample_command(mode, scale, size, interpolation, clamp)
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    if mode == "scale":
        width, height = int(info.width * scale + 0.5), int(info.height * scale + 0.5)
    elif mode == "width":
        width, height = size, int(info.height * size / info.width + 0.5)
    elif mode == "height":
        width, height = int(info.width * size / info.height + 0.5), size
    elif info.width > info.height:
        width, height = size, int(info.height * size / info.width + 0.5)
    else:
        width, height = int(info.width * size / info.height + 0.5), size
    if min(width, height) < 1:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "The scaled image dimensions must be positive")
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a resized image")
        actual, _ = fits.inspect_fits(result)
        if (actual.width, actual.height) != (width, height):
            raise errors.StorageError("SIRIL_RUN_FAILED", "Unexpected output dimensions")
        target = scope.output(work, "image_result", "result.fit")
        target.parent.mkdir(parents=True)
        result.replace(target)
        checkpoint()
        scope.publish(work, files=(target,))
        return scope.output(scope.root, "image_result", "result.fit")


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class ResizeNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Resize Image", category=COMMANDS["resample"].category,
                description="Resize one image or a folder of FITS frames. Resampling clears WCS; demosaic CFA images first.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To resize · File path", optional=True),
                    FolderPath.Input("folder_path", display_name="To resize · Folder path", optional=True),
                    io.Combo.Input("mode", options=list(MODES), default="scale", display_name="Resize by", tooltip="Choose how to set the output size.\n\nScale: multiply both dimensions.\nWidth: set the width.\nHeight: set the height.\nLongest side: set the longer dimension.\n\nAspect ratio is retained. Batch processing uses Scale only."),
                    io.Float.Input("scale", default=0.5, min=-float_info.max, max=float_info.max, step=0.01, round=False, display_name="Scale", tooltip="Set the image scale. Values below 1 reduce size; values above 1 enlarge it. Resampling does not add real detail. A scale of 1 cannot be processed."),
                    io.Int.Input("size", default=1024, min=1, max=2147483647, display_name="Target size (px)", tooltip="Set the target width, height, or longest side in pixels. Available only for a single image in the corresponding mode."),
                    io.Combo.Input("interpolation", options=list(INTERPOLATIONS), default="lanczos4", display_name="Interpolation", tooltip="Choose how pixel values are calculated.\n\nNearest neighbor: fast, but may appear blocky.\nLinear: generally smoother, but may lose detail.\nBicubic: may preserve detail but produce ringing.\nLanczos4: may preserve detail but produce ringing.\nArea: can be useful when reducing size."),
                    io.Boolean.Input("clamp", default=True, display_name="Clamp interpolation", tooltip="Control whether interpolation overshoot is limited.\n\nOn: limit overshoot to reduce artifacts.\nOff: allow overshoot, which can produce artifacts.\n\nApplies to Bicubic and Lanczos4; batch processing always enables it."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Resized · File path", tooltip="Resized image path, available for a file input."), FolderPath.Output(id="folder_result", display_name="Resized · Folder path", tooltip="Resized images, available for a folder input.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", folder_path="", mode="scale", scale=0.5, size=1024, interpolation="lanczos4", clamp=True, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            storage = cls.storage()
            scope = cls.result_scope(astrophoto_result_scope, "resample")
            with storage.formal_processing:
                if folder_path:
                    result, report = resize_batch(storage, cls.runtime.processing_bundle.software, folder_path, scope, scale, interpolation, throw_exception_if_processing_interrupted)
                    return cls.path_output(None, result, ui={"astrophoto_batch": [report]})
                result = resize_single(storage, cls.runtime.processing_bundle.software, image_path, scope, mode, scale, size, interpolation, clamp, throw_exception_if_processing_interrupted)
                return cls.path_output(result, None)

    return ResizeNode


DEFINITION = NodeDefinition("resample", "AstroPhotoSiril_resample", {
    "display_name": "图像缩放", "description": "缩放单张图像或一组 FITS 帧。缩放会清除 WCS；CFA 图像建议先去马赛克。",
    "inputs": {"image_path": {"name": "待缩放 · 文件路径"}, "folder_path": {"name": "待缩放 · 文件夹路径"},
        "mode": {"name": "缩放方式", "tooltip": "选择如何设置输出尺寸。\n\n倍率：按比例缩放宽和高。\n宽度：指定输出宽度。\n高度：指定输出高度。\n最长边：指定较长边的尺寸。\n\n图像保持原有宽高比；批量处理仅使用倍率。"},
        "scale": {"name": "缩放倍率", "tooltip": "控制宽高缩放比例。\n\n小于 1 缩小图像，大于 1 放大图像；放大不会增加真实细节。倍率为 1 时无法处理。"},
        "size": {"name": "目标尺寸（像素）", "tooltip": "设置目标宽度、高度或最长边的像素数。仅单张图像对应模式可用。"},
        "interpolation": {"name": "插值方法", "tooltip": "选择如何计算缩放后的像素。\n\n最近邻：速度较快，但可能呈块状。\n线性：通常较平滑，但可能损失细节。\n双三次：可能保留细节，但可能产生振铃。\nLanczos4：可能保留细节，但可能产生振铃。\n区域：可用于缩小图像。"},
        "clamp": {"name": "限制插值范围", "tooltip": "控制是否限制插值过冲。\n\n开启：限制过冲，有助于减少伪影。\n关闭：允许过冲，可能产生伪影。\n\n适用于双三次和 Lanczos4；批量处理固定开启。"}},
    "outputs": {"0": {"name": "缩放结果 · 文件路径", "tooltip": "单张输入的缩放结果路径。"}, "1": {"name": "缩放结果 · 文件夹路径", "tooltip": "批量输入的缩放结果文件夹。"}},
}, load_node, {"id": "resample", "title": "Resize Image", "title_zh": "图像缩放", "description": "Resize one image or a folder of FITS frames.", "description_zh": "缩放单张图像或一组 FITS 帧。", "search_aliases": ["resample", "resize", "图像缩放"]})
