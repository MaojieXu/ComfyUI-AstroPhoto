"""Apply a user-supplied colour conversion matrix to RGB FITS images."""

import math
from pathlib import Path
from sys import float_info

from .._dependencies import errors, fits, locations
from .cropping import crop_frames
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote

MATRIX_KEYS = tuple(f"m{row}{column}" for row in range(3) for column in range(3))
DEFAULT_MATRIX = tuple(1.0 if row == column else 0.0 for row in range(3) for column in range(3))
DEFAULT_GAMMA = 1.0


def ccm_command(matrix, gamma=DEFAULT_GAMMA, *, batch=False):
    if (len(matrix) != 9 or any(type(value) not in (int, float) or not math.isfinite(value) for value in matrix)
            or type(gamma) not in (int, float) or not math.isfinite(gamma) or not 0 <= gamma <= 10):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid color matrix or gamma")
    args = ["seqccm source_" if batch else "ccm", *(format(value, ".17g") for value in matrix), format(gamma, ".17g")]
    if batch:
        args.append("-prefix=ccm_")
    return " ".join(args)


def check_finite(path):
    """Do not publish invalid results even if Siril reported success."""
    import numpy as np
    from astropy.io import fits as astropy_fits

    with astropy_fits.open(path, memmap=True) as hdus:
        _, hdu = fits.image_hdu(hdus)
        pixels = hdu.data
        for layer in pixels:
            if not np.isfinite(layer).all():
                raise errors.StorageError("SIRIL_RUN_FAILED", "Color conversion produced non-finite pixels")
        del pixels


def check_rgb(info):
    if info.channels != 3:
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Color conversion requires an RGB image")


def convert_single(runtime, software, image_path, scope_id, matrix, gamma, interrupted):
    command = ccm_command(matrix, gamma)
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    check_rgb(info)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a color-converted image")
        output_info, _ = fits.inspect_fits(result)
        check_output(info, output_info)
        check_finite(result)
        return publish_frame(scope, work, result, checkpoint)


def convert_batch(runtime, software, folder, scope_id, matrix, gamma, interrupted):
    from ..batch import process_batch

    command = ccm_command(matrix, gamma, batch=True)
    frames = crop_frames(folder)

    def prepare_frame(_frame, info):
        check_rgb(info)
        return ()

    def validate_output(info, output):
        if (info.width, info.height, info.channels) != (output.width, output.height, output.channels):
            raise errors.StorageError("SIRIL_FRAME_INVALID", "Unexpected color-converted frame dimensions")

    def validating_runner(cli, staged, scratch, commands, checkpoint, **options):
        log = run_script(cli, staged, scratch, commands, checkpoint, **options)
        for result in staged.glob("ccm_source_*.fit"):
            checkpoint()
            check_finite(result)
        return log

    (output,), report = process_batch(runtime, software, folder, scope_id, interrupted, command,
        (("folder_result", "ccm_"),), frames=frames, prepare_frame=prepare_frame,
        validate_output=validate_output, runner=validating_runner, sequence_name="source_",
        group_key=lambda _, info: (info.width, info.height, info.channels))
    return output, report


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class ColorMatrixNode(SirilNode):
        @classmethod
        def define_schema(cls):
            inputs = [ImagePath.Input("image_path", display_name="To convert · File path", optional=True,
                        tooltip="Connect a demosaiced RGB image. Connect either a file or a folder."),
                      FolderPath.Input("folder_path", display_name="To convert · Folder path", optional=True,
                        tooltip="Connect a folder of RGB frames. Connect either a file or a folder.")]
            colors = ("red", "green", "blue")
            for index, key in enumerate(MATRIX_KEYS):
                target, source = colors[index // 3], colors[index % 3]
                inputs.append(io.Float.Input(key, default=DEFAULT_MATRIX[index], min=-float_info.max, max=float_info.max,
                    step=0.01, round=False, display_name=f"{target.capitalize()} ← {source.capitalize()}",
                    tooltip=f"Control the contribution of input {source} to output {target}.\n\nIncrease or decrease this coefficient to change that contribution. The resulting color also depends on all other coefficients and the input image.\n\nThe initial matrix is the identity matrix."))
            inputs.extend([io.Float.Input("gamma", default=DEFAULT_GAMMA, min=0.0, max=10.0, step=0.01,
                    display_name="Gamma", tooltip="Control the exponent applied after mixing the RGB channels.\n\nSiril raises each mixed channel to 1/gamma. A value of 1 leaves the mixed values unchanged; 0 can produce extreme results. Negative mixed values and fractional exponents can produce non-finite pixels, which are rejected.\n\nSiril accepts 0–10 and defaults to 1."), cls.scope_input()])
            return io.Schema(node_id=DEFINITION.node_id, display_name="Color Matrix Conversion", category=COMMANDS["ccm"].category,
                description="Apply a supplied 3×3 color matrix to RGB images; this does not perform automatic color calibration.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"], inputs=inputs,
                outputs=[ImagePath.Output(id="image_result", display_name="Converted · File path", tooltip="Converted RGB image for a file input."),
                         FolderPath.Output(id="folder_result", display_name="Converted · Folder path", tooltip="Converted RGB images for a folder input.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", folder_path="", m00=1., m01=0., m02=0., m10=0., m11=1., m12=0., m20=0., m21=0., m22=1., gamma=1., astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            storage = cls.storage()
            scope = cls.result_scope(astrophoto_result_scope, "ccm")
            matrix = (m00, m01, m02, m10, m11, m12, m20, m21, m22)
            with storage.formal_processing:
                if folder_path:
                    result, report = convert_batch(storage, cls.runtime.processing_bundle.software, folder_path, scope, matrix, gamma, throw_exception_if_processing_interrupted)
                    return cls.path_output(None, result, ui={"astrophoto_batch": [report]})
                result = convert_single(storage, cls.runtime.processing_bundle.software, image_path, scope, matrix, gamma, throw_exception_if_processing_interrupted)
                return cls.path_output(result, None)

    return ColorMatrixNode


colors_zh = ("红", "绿", "蓝")
inputs_zh = {
    "image_path": {"name": "待转换 · 文件路径", "tooltip": "连接已经去马赛克的 RGB 图像。文件与文件夹输入二选一。"},
    "folder_path": {"name": "待转换 · 文件夹路径", "tooltip": "连接包含 RGB 图像帧的文件夹。文件与文件夹输入二选一。"},
    "gamma": {"name": "伽马", "tooltip": "控制 RGB 通道混合后应用的指数。\n\nSiril 对混合结果取 1/伽马 次幂。1 保持混合结果不变；0 可能产生极端结果。混合值为负且指数为非整数时可能产生非有限像素，节点会拒绝此类结果。\n\nSiril 接受 0–10，省略时为 1。"},
}
for index, key in enumerate(MATRIX_KEYS):
    target, source = colors_zh[index // 3], colors_zh[index % 3]
    inputs_zh[key] = {"name": f"{target} ← {source}", "tooltip": f"控制输入{source}通道对输出{target}通道的贡献。\n\n可增大或减小系数来调整贡献；最终颜色还取决于其他系数及输入图像。\n\n初始矩阵为单位矩阵。"}

DEFINITION = NodeDefinition("ccm", "AstroPhotoSiril_ccm", {
    "display_name": "颜色矩阵转换", "description": "对 RGB 图像应用指定的 3×3 颜色矩阵；不执行自动颜色校准。",
    "inputs": inputs_zh,
    "outputs": {"0": {"name": "转换结果 · 文件路径", "tooltip": "单张输入的 RGB 转换结果文件路径。"},
                "1": {"name": "转换结果 · 文件夹路径", "tooltip": "批量输入的 RGB 转换结果文件夹路径。"}},
}, load_node, {"id": "ccm", "title": "Color Matrix Conversion", "title_zh": "颜色矩阵转换", "description": "Apply a color conversion matrix to RGB images.", "description_zh": "对 RGB 图像应用颜色转换矩阵。", "search_aliases": ["ccm", "seqccm", "color matrix", "颜色矩阵转换"]})
