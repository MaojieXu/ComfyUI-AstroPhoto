"""Siril midtones transfer for an image or a native sequence."""

import math
import struct
from pathlib import Path

from .._dependencies import errors, fits as frame_io, locations
from .auto_ghs import check_finite_image
from .cropping import crop_frames
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote


DIRECTIONS = ("forward", "inverse")
CHANNELS = ("all", "R", "G", "B", "RG", "RB", "GB")
DESCRIPTION = "Apply a midtones transfer or its approximate inverse to one image or a supported sequence."
DESCRIPTION_ZH = "对单张图像或支持的图像序列应用中间调传递，也可对单张图像近似逆向处理。"
HELP = {
    "direction": "Choose the transfer direction.\n\nForward: adjust the tonal range of one image or a sequence.\nInverse: approximately undo a previous transfer using the same parameters on one image. Clipped details cannot be restored.\n\nInverse is unavailable for a folder.",
    "low": "Control the black point of the transfer.\n\nIncrease it to make more dark pixels black, possibly losing faint details; decrease it to retain more shadows and background.\n\nSiril accepts 0 ≤ low < 1. If low is at least high, the forward result becomes a step function.",
    "mid": "Control the balance of the midtones.\n\nFor a forward transfer, decrease it to brighten midtones or increase it to darken them; the inverse direction behaves oppositely.\n\nWith low 0 and high 1, 0.5 leaves values within 0–1 unchanged. Siril accepts 0 < mid < 1.",
    "high": "Control the white point of the transfer.\n\nDecrease it to make more bright pixels white, possibly losing highlight detail; increase it to preserve more highlights.\n\nSiril accepts 0 < high ≤ 1. If high is at most low, the forward result becomes a step function.",
    "channels": "Choose the RGB channels to process.\n\nAll: apply the transfer to all channels; use this for monochrome images.\nR, G, B, RG, RB, GB: process only the selected RGB channels; the others remain unchanged.\n\nPartial selections require RGB input.",
}
HELP_ZH = {
    "direction": "选择中间调传递的方向。\n\n正向：调整单张图像或图像序列的亮度范围。\n逆向：使用相同参数近似撤销单张图像的传递；已裁剪的细节无法恢复。\n\n文件夹输入不能使用逆向。",
    "low": "控制传递的黑点。\n\n增大时更多暗像素变黑，可能丢失微弱细节；减小时保留更多暗部和背景。\n\nSiril 接受 0≤黑点<1。黑点大于或等于白点时，正向结果会变成阶跃。",
    "mid": "控制中间调的平衡。\n\n正向处理时，减小通常使中间调变亮，增大通常使其变暗；逆向处理的变化方向相反。\n\n黑点为 0、白点为 1 时，0.5 保持 0–1 内的数值不变。Siril 接受 0<中间调<1。",
    "high": "控制传递的白点。\n\n减小时更多亮像素变白，可能丢失高光细节；增大时保留更多亮部。\n\nSiril 接受 0<白点≤1。白点小于或等于黑点时，正向结果会变成阶跃。",
    "channels": "选择需要处理的 RGB 通道。\n\n全部：处理所有通道；单色图像使用此选项。\nR、G、B、RG、RB、GB：只处理所选 RGB 通道，其他通道保持不变。\n\n选择部分通道时输入必须是 RGB 图像。",
}


def mtf_command(*, direction="forward", low=0.0, mid=0.5, high=1.0, channels="all", batch=False):
    if direction not in DIRECTIONS or channels not in CHANNELS or (batch and direction == "inverse"):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Inverse transfer is not available for sequences, or a selection is invalid.")
    numbers = (low, mid, high)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in numbers):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "MTF values must be finite numbers.")
    # Siril parses these numbers into 32-bit floats before checking boundaries.
    try:
        a, b, c = (struct.unpack("f", struct.pack("f", x))[0] for x in numbers)
    except (OverflowError, struct.error) as exc:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "MTF values exceed the numeric representation.") from exc
    if not (0 <= a < 1 and 0 < b < 1 and 0 < c <= 1):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "MTF values are outside Siril's supported range.")
    command = "seqmtf source_" if batch else ("mtf" if direction == "forward" else "invmtf")
    command += " " + " ".join(format(v, ".17g") for v in numbers)
    if channels != "all":
        command += f" {channels}"
    if batch:
        command += " -prefix=mtf_"
    return command


def check_input(info, channels):
    if info.channels not in (1, 3) or (channels != "all" and info.channels != 3):
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Partial RGB channel selection requires an RGB image.")


def validate_frame(path):
    try:
        check_finite_image(path)
    except errors.StorageError as exc:
        raise errors.StorageError("SIRIL_FRAME_INVALID", "The MTF output has invalid pixels.") from exc


def transfer_single(runtime, software, image_path, scope_id, interrupted, **values):
    command = mtf_command(**values)
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = frame_io.inspect_fits(source)
    check_input(info, values.get("channels", "all"))
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        output, _ = frame_io.inspect_fits(result)
        check_output(info, output)
        validate_frame(result)
        return publish_frame(scope, work, result, checkpoint)


def transfer_batch(runtime, software, folder_path, scope_id, interrupted, **values):
    from ..batch import process_batch

    command = mtf_command(batch=True, **values)
    frames = crop_frames(folder_path)
    channels = values.get("channels", "all")

    def prepare_frame(_frame, info):
        check_input(info, channels)
        return ()

    def validate_output(original, result):
        try:
            check_output(original, result)
        except errors.StorageError as exc:
            raise errors.StorageError("SIRIL_FRAME_INVALID", "The MTF output has an unexpected layout.") from exc

    (output,), report = process_batch(runtime, software, folder_path, scope_id, interrupted, command,
        (("folder_result", "mtf_"),), frames=frames, prepare_frame=prepare_frame,
        validate_output=validate_output, validate_file=validate_frame, sequence_name="source_", propagate_cfa_identity=True,
        group_key=lambda _, info: (info.width, info.height, info.channels))
    return output, report


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class MidtonesNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Midtones Transfer", category=COMMANDS["mtf"].category,
                description=DESCRIPTION, search_aliases=["mtf", "invmtf", "seqmtf", "中间调传递"],
                inputs=[
                    ImagePath.Input("image_path", optional=True, display_name="To process · File path", tooltip="Connect one monochrome or RGB image; use either a file or a folder."),
                    FolderPath.Input("folder_path", optional=True, display_name="To process · Folder path", tooltip="Connect a folder of images for forward transfer; use either a folder or a file."),
                    io.Combo.Input("direction", options=list(DIRECTIONS), default="forward", display_name="Direction", tooltip=HELP["direction"]),
                    io.Float.Input("low", default=0.0, min=0.0, max=1.0, step=0.01, round=False, display_name="Black point", tooltip=HELP["low"]),
                    io.Float.Input("mid", default=0.5, min=0.0, max=1.0, step=0.01, round=False, display_name="Midtones", tooltip=HELP["mid"]),
                    io.Float.Input("high", default=1.0, min=0.0, max=1.0, step=0.01, round=False, display_name="White point", tooltip=HELP["high"]),
                    io.Combo.Input("channels", options=list(CHANNELS), default="all", display_name="Channels", tooltip=HELP["channels"]),
                    cls.scope_input(),
                ], outputs=[
                    ImagePath.Output(id="image_result", display_name="Processed · File path", tooltip="Processed image for a file input."),
                    FolderPath.Output(id="folder_result", display_name="Processed · Folder path", tooltip="Successfully processed images for a folder input."),
                ], hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", folder_path="", astrophoto_result_scope="", **values):
            from comfy.model_management import throw_exception_if_processing_interrupted
            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder.")
            storage = cls.storage()
            scope = cls.result_scope(astrophoto_result_scope, "midtones")
            with storage.formal_processing:
                if folder_path:
                    result, report = transfer_batch(storage, cls.runtime.processing_bundle.software, folder_path, scope, throw_exception_if_processing_interrupted, **values)
                    return cls.path_output(None, result, ui={"astrophoto_batch": [report]})
                result = transfer_single(storage, cls.runtime.processing_bundle.software, image_path, scope, throw_exception_if_processing_interrupted, **values)
                return cls.path_output(result, None)

    return MidtonesNode


DEFINITION = NodeDefinition("mtf", "AstroPhotoSiril_mtf", {
    "display_name": "中间调传递", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待处理 · 文件路径", "tooltip": "连接一张单色或 RGB 图像；与文件夹输入二选一。"},
        "folder_path": {"name": "待处理 · 文件夹路径", "tooltip": "连接图像文件夹以进行正向处理；与文件输入二选一。"},
        **{key: {"name": name, "tooltip": HELP_ZH[key]} for key, name in (("direction", "处理方向"), ("low", "黑点"), ("mid", "中间调"), ("high", "白点"), ("channels", "处理通道"))},
    }, "outputs": {"0": {"name": "处理结果 · 文件路径", "tooltip": "文件输入时得到的处理结果。"},
                   "1": {"name": "处理结果 · 文件夹路径", "tooltip": "文件夹输入时成功处理的图像。"}},
}, load_node, {"id": "mtf", "title": "Midtones Transfer", "title_zh": "中间调传递", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "usage": "", "requires": [], "search_aliases": ["mtf", "invmtf", "seqmtf", "中间调传递"]})
