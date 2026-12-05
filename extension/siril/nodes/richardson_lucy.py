"""Richardson–Lucy deconvolution with a stable, explicit PSF."""

import math
import shutil
import struct
from functools import partial
from pathlib import Path

from .._dependencies import errors, fits, locations
from .cropping import crop_frames
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from .psf_generation import validate_psf
from ..session import quote

DEFAULTS = {"iterations": 10, "method": "gradient", "step": 0.0003, "regularization": "none",
            "alpha": 3000.0, "stop_enabled": False, "stop": 0.002}


def rl_command(psf_path, iterations=10, method="gradient", step=0.0003, regularization="none", alpha=3000.0,
               stop_enabled=False, stop=0.002, *, batch=False):
    if (not isinstance(psf_path, str) or not psf_path or any(ord(c) < 32 or ord(c) == 127 for c in psf_path)
            or type(iterations) is not int or not 1 <= iterations <= 100000
            or method not in ("gradient", "multiplicative") or regularization not in ("none", "tv", "fh")
            or type(stop_enabled) is not bool):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    def valid(value, low, high, *, exclusive=False):
        return type(value) in (int, float) and math.isfinite(value) and (value > low if exclusive else value >= low) and value <= high
    if method == "gradient" and not valid(step, 0, 1):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Gradient step must be between 0 and 1.")
    if regularization != "none":
        if not valid(alpha, 0, 100000, exclusive=True):
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Regularization alpha must be greater than 0 and at most 100000.")
        alpha_float = struct.unpack("f", struct.pack("f", alpha))[0]
        if alpha_float == 0 or 1 / alpha_float > 3.4028234663852886e38:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Regularization alpha is too small for Siril's floating-point calculation.")
    if stop_enabled and not valid(stop, 0, 1):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Stopping threshold must be between 0 and 1.")
    args = ["seqrl src_" if batch else "rl", f"-iters={iterations}"]
    if method == "gradient":
        args.append(f"-gdstep={step:.17g}")
    else:
        args.append("-mul")
    if regularization != "none":
        args.extend(("-" + regularization, f"-alpha={alpha:.17g}"))
    if stop_enabled:
        args.append(f"-stop={stop:.17g}")
    return " ".join(args)


def rl_psf_load_command(psf_path):
    if not isinstance(psf_path, str) or not psf_path or any(ord(c) < 32 or ord(c) == 127 for c in psf_path):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Provide a valid PSF path.")
    return f"makepsf load {quote(psf_path)}"


def validate_output(path):
    import numpy as np
    from astropy.io import fits as astrofits

    try:
        with astrofits.open(path, memmap=False) as hdus:
            _, hdu = fits.image_hdu(hdus)
            if not np.isfinite(hdu.data).all():
                raise errors.StorageError("SIRIL_FRAME_INVALID", "Deconvolution produced non-finite pixels.")
    except (OSError, ValueError, TypeError) as exc:
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Deconvolution output is not a valid FITS image.") from exc


def batch_runner(cli, staged, script_directory, commands, checkpoint, *, psf_path, **options):
    """Load the first staged image before seqrl so Siril initializes its image context."""
    if not commands or not commands[-1].startswith("seqrl src_ "):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Expected a Richardson–Lucy sequence command.")
    frames = sorted(staged.glob("src_*.fit"))
    if not frames:
        raise errors.StorageError("SIRIL_RUN_FAILED", "No staged frame is available for deconvolution.")
    options["manage_process_tree"] = True
    return run_script(cli, staged, script_directory,
                      (*commands[:-1], f"load {quote(frames[0].name)}", rl_psf_load_command(psf_path), commands[-1]),
                      checkpoint, **options)


def validate_batch_geometry(source, output):
    if (source.width, source.height, source.channels) != (output.width, output.height, output.channels):
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Deconvolution output has unexpected dimensions.")


def deconvolve(runtime, software, image_path, folder_path, psf_path, scope_id, interrupted, **values):
    if bool(image_path) == bool(folder_path):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Connect exactly one image or folder.")
    _, original_psf = locations.resolve_input(runtime, psf_path)
    before, _ = fits.inspect_fits(original_psf)
    validate_psf(original_psf)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        snapshot = Path(directory) / "kernel.fit"
        shutil.copyfile(original_psf, snapshot)
        after, _ = fits.inspect_fits(original_psf)
        if before.revision != after.revision:
            raise errors.StorageError("SOURCE_CHANGED", "PSF changed while preparing deconvolution.")
        validate_psf(snapshot)
        if folder_path:
            from ..batch import process_batch
            command = rl_command(snapshot.as_posix(), batch=True, **values)
            (result,), report = process_batch(runtime, software, folder_path, scope_id, interrupted, command,
                (("folder_result", "dec_"),), frames=crop_frames(folder_path),
                runner=partial(batch_runner, psf_path=snapshot.as_posix()),
                validate_output=validate_batch_geometry, validate_file=validate_output)
            return result, report
        command = rl_command(snapshot.as_posix(), **values)
        _, source = locations.resolve_input(runtime, image_path)
        info, _ = fits.inspect_fits(source)
        cli, checkpoint = script_target(runtime, software, interrupted)
        with prepare_result(scope) as directory:
            work = Path(directory)
            log = run_script(cli, work, work, (f"load {quote(source.as_posix())}", rl_psf_load_command(snapshot.as_posix()), command, "save result"), checkpoint, timeout=3600, manage_process_tree=True)
            if "Richardson-Lucy deconvolution" not in log:
                raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not report Richardson–Lucy processing.")
            output = work / "result.fit"
            output_info, _ = fits.inspect_fits(output)
            check_output(info, output_info)
            validate_output(output)
            return publish_frame(scope, work, output, checkpoint), None


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class RichardsonLucyNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Richardson–Lucy Deconvolution", category=COMMANDS["rl"].category,
                description="Restore one image or a sequence using an explicit point-spread function.", search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To restore · File path", optional=True, tooltip="Connect one image, or connect a folder instead. Use a demosaiced image."),
                        FolderPath.Input("folder_path", display_name="To restore · Folder path", optional=True, tooltip="Connect a folder of FITS frames, or connect one image instead. Every frame uses the same PSF."),
                        ImagePath.Input("psf_path", display_name="PSF · File path", tooltip="Connect a finite square FITS point-spread function with positive sum. An even-sized PSF is cropped by Siril. The same PSF is used for all frames."),
                        io.Int.Input("iterations", default=10, min=1, max=100000, display_name="Iterations", tooltip="Set the maximum number of Richardson–Lucy iterations.\n\nIncrease to attempt more restoration; decrease if noise or ringing becomes pronounced. More iterations can enhance detail but also amplify artifacts."),
                        io.Combo.Input("method", options=["gradient", "multiplicative"], default="gradient", display_name="Update method", tooltip="Choose the Richardson–Lucy update method.\n\nGradient: update using a configurable step.\nMultiplicative: use multiplicative updates without a gradient step."),
                        io.Float.Input("step", default=0.0003, min=0.0, max=1.0, step=0.0001, round=False, display_name="Gradient step", tooltip="Control the update step for gradient descent.\n\nAdjust when updates are too slow or create artifacts; the result depends on the image.\n\nOnly used with Gradient. 0.0003 is Siril 1.4.5's implementation default."),
                        io.Combo.Input("regularization", options=["none", "tv", "fh"], default="none", display_name="Regularization", tooltip="Choose the regularization.\n\nNone: do not regularize.\nTV: use total variation.\nFH: use the Frobenius norm of the Hessian.\n\nUse regularization to constrain unstable solutions; its effect depends on the image."),
                        io.Float.Input("alpha", default=3000.0, min=1.401298464324817e-45, max=100000, display_name="Regularization alpha", tooltip="Control regularization strength.\n\nSmaller positive values apply stronger regularization; increase when the result is overly constrained.\n\nOnly used with TV or FH. Zero is rejected because Siril can produce non-finite pixels."),
                        io.Boolean.Input("stop_enabled", default=False, display_name="Stop early", tooltip="Control early stopping.\n\nOn: stop when the average relative change falls below the threshold.\nOff: use the iteration limit."),
                        io.Float.Input("stop", default=0.002, min=0.0, max=1.0, step=0.001, round=False, display_name="Stopping threshold", tooltip="Set the average relative-change threshold for early stopping.\n\nA larger value generally stops sooner; a smaller value can require more iterations.\n\nOnly used when early stopping is enabled."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Restored · File path", tooltip="Path of the restored single image."),
                         FolderPath.Output(id="folder_result", display_name="Restored · Folder path", tooltip="Folder containing successfully restored frames.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, psf_path, image_path="", folder_path="", iterations=10, method="gradient", step=0.0003,
                    regularization="none", alpha=3000.0, stop_enabled=False, stop=0.002, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result, report = deconvolve(storage, cls.runtime.processing_bundle.software, image_path, folder_path, psf_path,
                    cls.result_scope(astrophoto_result_scope, "rl"), throw_exception_if_processing_interrupted,
                    iterations=iterations, method=method, step=step, regularization=regularization, alpha=alpha, stop_enabled=stop_enabled, stop=stop)
            return cls.path_output(None, result, ui={"astrophoto_batch": [report]}) if folder_path else cls.path_output(result, None)

    return RichardsonLucyNode


DEFINITION = NodeDefinition("rl", "AstroPhotoSiril_rl", {
    "display_name": "Richardson–Lucy 反卷积", "description": "使用指定点扩散函数恢复单张或一组图像。",
    "inputs": {
        "image_path": {"name": "待恢复 · 文件路径", "tooltip": "连接单张图像，或改为连接文件夹。使用已去马赛克图像。"},
        "folder_path": {"name": "待恢复 · 文件夹路径", "tooltip": "连接 FITS 帧文件夹，或改为连接单张图像。所有帧使用相同的 PSF。"},
        "psf_path": {"name": "PSF · 文件路径", "tooltip": "连接像素有限、方形且总和为正的 FITS 点扩散函数。偶数边长的 PSF 会由 Siril 裁剪；所有帧使用同一 PSF。"},
        "iterations": {"name": "迭代次数", "tooltip": "设置 Richardson–Lucy 的最大迭代次数。\n\n需要尝试恢复更多细节时可提高；噪声或振铃明显时可降低。迭代更多可能增强细节，也可能放大伪影。"},
        "method": {"name": "更新方法", "tooltip": "选择 Richardson–Lucy 的更新方法。\n\n梯度下降：使用可配置的步长更新。\n乘法：使用乘法更新，不使用梯度步长。"},
        "step": {"name": "梯度步长", "tooltip": "控制梯度下降的更新步长。\n\n更新过慢或出现伪影时可调整，效果取决于图像。\n\n仅梯度下降使用；0.0003 是 Siril 1.4.5 实际实现的默认值。"},
        "regularization": {"name": "正则化", "tooltip": "选择正则化方式。\n\n无：不执行正则化。\nTV：使用全变分。\nFH：使用 Hessian 矩阵的 Frobenius 范数。\n\n正则化可约束不稳定结果，实际效果取决于图像。"},
        "alpha": {"name": "正则化 alpha", "tooltip": "控制正则化强度。\n\n正数越小正则化越强；结果受到过度约束时可增大。\n\n仅 TV 或 FH 使用。0 会使 Siril 可能产生非有限像素，因此不能使用。"},
        "stop_enabled": {"name": "提前停止", "tooltip": "控制是否启用提前停止。\n\n开启：平均相对变化低于阈值时提前停止。\n关闭：运行到迭代次数上限。"},
        "stop": {"name": "停止阈值", "tooltip": "设置提前停止的平均相对变化阈值。\n\n数值较大通常更早停止；较小可能需要更多迭代。\n\n仅开启提前停止时使用。"},
    }, "outputs": {"0": {"name": "恢复结果 · 文件路径", "tooltip": "单张反卷积结果的文件路径。"}, "1": {"name": "恢复结果 · 文件夹路径", "tooltip": "包含成功恢复帧的文件夹路径。"}},
}, load_node, {"id": "rl", "title": "Richardson–Lucy Deconvolution", "title_zh": "Richardson–Lucy 反卷积", "description": "Restore one image or a sequence using an explicit PSF.", "description_zh": "使用指定点扩散函数恢复单张或一组图像。", "search_aliases": ["rl", "seqrl", "Richardson Lucy", "Richardson–Lucy 反卷积"]})
