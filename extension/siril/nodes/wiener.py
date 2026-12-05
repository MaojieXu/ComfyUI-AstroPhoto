"""Wiener deconvolution using a stable PSF for native sequences."""

import math
from functools import partial
from pathlib import Path

from .._dependencies import errors, fits, manager, paths, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote
from ..stretch_common import check_finite


def wiener_command(alpha=500.0, psf=None, *, batch=False):
    if type(alpha) not in (int, float) or not math.isfinite(alpha) or not 0 <= alpha <= 100000:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid Wiener alpha")
    if batch and not psf:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "A PSF is required for batch Wiener deconvolution")
    return ("seqwiener src" if batch else "wiener") + f" -alpha={alpha:.17g}"


def psf_load_command(psf):
    if not psf:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "A PSF file is required")
    return "makepsf load " + quote(Path(psf).as_posix())


def batch_runner(cli, staged, script_directory, commands, checkpoint, *, psf, **options):
    """Load the current retry group's first frame before loading its fixed kernel."""
    frames = sorted(staged.glob("src_*.fit"))
    if not frames or not commands or not commands[-1].startswith("seqwiener src "):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Expected a staged Wiener sequence")
    return run_script(cli, staged, script_directory,
                      (*commands[:-1], f"load {quote(frames[0].name)}", psf_load_command(psf), commands[-1]),
                      checkpoint, manage_process_tree=True, **options)


def validate_psf(path):
    """Check a FITS PSF before it is passed to the external processor."""
    import numpy as np
    from astropy.io import fits as astrofits

    try:
        with astrofits.open(path, memmap=False) as hdus:
            _, image = fits.image_hdu(hdus)
            data = image.data
            channels = data[np.newaxis, ...] if data.ndim == 2 else data
            if (data.shape[-1] != data.shape[-2] or not np.isfinite(data).all() or np.any(data < 0)
                    or any(not math.isfinite(float(channel.sum(dtype=np.float64)))
                           or float(channel.sum(dtype=np.float64)) <= 0 for channel in channels)):
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "PSF must be square, finite, nonnegative and have positive channel sums")
    except (OSError, ValueError, TypeError) as exc:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "The PSF must be a readable FITS image") from exc


def snapshot_psf(runtime, value, work, checkpoint):
    _, source = locations.resolve_input(runtime, value)
    source = paths.checked_path(source)
    snapshot = Path(work) / "wiener-psf.fit"
    manager.stage_copy(source, snapshot, manager.fingerprint(manager.source_stat(source)), checkpoint, checksum=True)
    validate_psf(snapshot)
    return snapshot


def deconvolve_image(runtime, software, image_path, psf_path, scope_id, interrupted, *, alpha=500.0):
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    wiener_command(alpha)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        kernel = snapshot_psf(runtime, psf_path, work, checkpoint) if psf_path else None
        command = wiener_command(alpha, kernel)
        load_psf = (psf_load_command(kernel),) if kernel else ()
        run_script(cli, work, work, ("setext fit", f"load {quote(source.as_posix())}", *load_psf, command, "save result"),
                   checkpoint, timeout=3600, manage_process_tree=True)
        result = work / "result.fit"
        output, _ = fits.inspect_fits(result)
        check_output(original, output)
        check_finite(result)
        return publish_frame(scope, work, result, checkpoint)


def deconvolve_batch(runtime, software, folder_path, psf_path, scope_id, interrupted, *, alpha=500.0):
    from ..batch import process_batch
    from .cropping import crop_frames

    if not psf_path:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Connect one PSF for batch Wiener deconvolution")
    wiener_command(alpha)
    source = paths.canonicalize_root(folder_path)
    frames = crop_frames(source)
    _, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        kernel = snapshot_psf(runtime, psf_path, directory, checkpoint)
        command = wiener_command(alpha, kernel, batch=True)

        def validate(original, output):
            if (original.width, original.height, original.channels) != (output.width, output.height, output.channels):
                raise errors.StorageError("SIRIL_FRAME_INVALID", "Unexpected Wiener output geometry")

        (result,), report = process_batch(runtime, software, source, scope_id, interrupted, command,
            (("folder_result", "dec_"),), frames=frames, validate_output=validate,
            validate_file=check_finite, group_key=lambda _path, info: (info.width, info.height, info.channels),
            runner=partial(batch_runner, psf=kernel))
        return result, report


DESCRIPTION = "Restore a single image or sequence using Wiener deconvolution."
DESCRIPTION_ZH = "使用 Wiener 反卷积处理单张图像或图像序列。"
ALIASES = ["wiener", "seqwiener", "Wiener deconvolution", "Wiener 反卷积"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class WienerNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Wiener Deconvolution",
                category=COMMANDS["wiener"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="To restore · File path", optional=True,
                                    tooltip="Connect one image; use either a file or a folder."),
                    FolderPath.Input("folder_path", display_name="To restore · Folder path", optional=True,
                                     tooltip="Connect a folder of FITS images; use either a folder or a file. A PSF is required."),
                    ImagePath.Input("psf_path", display_name="PSF · File path", optional=True,
                        tooltip="Connect a square FITS point-spread function. Required for a folder. For one image, leave unconnected for blind estimation. Siril crops even-sized kernels by one row and column."),
                    io.Float.Input("alpha", default=500.0, min=0.0, max=100000.0, step=1.0, round=False,
                        display_name="Wiener alpha", tooltip="Control the inverse regularization value used by Siril.\n\nIncrease to emphasize detail if the result remains blurred; decrease if noise or ringing grows. Larger values generally weaken regularization.\n\n0 is accepted by Siril but produced a black image in testing. 500 corresponds to Siril's default."),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="image_result", display_name="Restored · File path", tooltip="Restored image for a file input."),
                         FolderPath.Output(id="folder_result", display_name="Restored · Folder path", tooltip="Successfully restored images for a folder input.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", folder_path="", psf_path="", alpha=500.0, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            storage = cls.storage()
            scope = cls.result_scope(astrophoto_result_scope, "wiener")
            with storage.formal_processing:
                if folder_path:
                    result, report = deconvolve_batch(storage, cls.runtime.processing_bundle.software, folder_path,
                        psf_path, scope, throw_exception_if_processing_interrupted, alpha=alpha)
                    return cls.path_output(None, result, ui={"astrophoto_batch": [report]})
                result = deconvolve_image(storage, cls.runtime.processing_bundle.software, image_path,
                    psf_path, scope, throw_exception_if_processing_interrupted, alpha=alpha)
                return cls.path_output(result, None)

    return WienerNode


DEFINITION = NodeDefinition("wiener", "AstroPhotoSiril_wiener", {
    "display_name": "Wiener 反卷积", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待恢复 · 文件路径", "tooltip": "连接单张图像，与文件夹输入二选一。"},
        "folder_path": {"name": "待恢复 · 文件夹路径", "tooltip": "连接 FITS 图像文件夹，与文件输入二选一。批量处理必须连接 PSF。"},
        "psf_path": {"name": "PSF · 文件路径", "tooltip": "连接正方形 FITS 点扩散函数。批量处理必须连接；单图不连接时使用盲估计。偶数尺寸的核会被 Siril 裁去一行和一列。"},
        "alpha": {"name": "Wiener Alpha", "tooltip": "控制 Siril 使用的正则化倒数。\n\n结果仍模糊时可提高以突出细节；噪声或振铃加重时可降低。值越大通常正则化越弱。\n\nSiril 接受 0，但实测 0 会产生全黑图像。500 对应 Siril 默认值。"},
    },
    "outputs": {"0": {"name": "恢复结果 · 文件路径", "tooltip": "单张输入的反卷积结果。"},
                "1": {"name": "恢复结果 · 文件夹路径", "tooltip": "批量输入的成功结果文件夹。"}},
}, load_node, {"title": "Wiener Deconvolution", "title_zh": "Wiener 反卷积", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
