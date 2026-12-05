"""Split Bregman deconvolution for a single image or native sequence."""

import math
from pathlib import Path
from shutil import copyfile

from .._dependencies import errors, fits, manager, paths, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote
from ..cli import SirilTemporaryDirectory
from ..stretch_common import check_finite

MIN_ALPHA = 2.938737278354183e-39
DEFAULT_ALPHA = 3000.0
DEFAULT_ITERS = 1


def check_sb_input(path):
    """Reject inputs for which Siril's SB implementation exits before processing."""
    import numpy as np
    from astropy.io import fits as astrofits

    with astrofits.open(path, mode="readonly", memmap=False) as hdus:
        _, hdu = fits.image_hdu(hdus)
        pixels = np.asarray(hdu.data, dtype=np.float32)
        if not np.isfinite(pixels).all():
            raise errors.StorageError("SIRIL_FRAME_INVALID", "SB input contains non-finite pixels")
        if pixels.ndim == 3:
            # A single-channel PSF makes Siril process only Y=(R+G+B)/sqrt(3).
            with np.errstate(over="ignore", invalid="ignore"):
                layer = (pixels[0] + pixels[1] + pixels[2]) / np.float32(np.sqrt(3.0))
        else:
            layer = pixels
        if not np.isfinite(layer).all() or float(np.max(layer)) == 0.0:
            raise errors.StorageError("SIRIL_FRAME_INVALID", "SB input has no valid nonzero processing layer")


def sb_command(alpha=DEFAULT_ALPHA, iters=DEFAULT_ITERS, psf_path=None, *, batch=False):
    try:
        valid_alpha = type(alpha) in (int, float) and math.isfinite(alpha)
    except OverflowError:
        valid_alpha = False
    if not valid_alpha or not MIN_ALPHA <= alpha <= 100000 or type(iters) is not int or not 1 <= iters <= 100000:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid Split Bregman parameters")
    if batch and not psf_path:
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Batch deconvolution requires a PSF file")
    command = "seqsb src" if batch else "sb"
    args = [command, f"-alpha={alpha:.17g}", f"-iters={iters}"]
    return " ".join(args)


def sb_operations(source, psf_path, alpha=DEFAULT_ALPHA, iters=DEFAULT_ITERS):
    """Load the input and kernel before parsing SB so Siril uses the actual PSF size."""
    commands = ["setcpu 1", "setext fit", f"load {quote(Path(source).as_posix())}"]
    if psf_path:
        commands.append(f"makepsf load {quote(Path(psf_path).as_posix())}")
    commands.append(sb_command(alpha, iters))
    return tuple(commands)


def prepare_psf(runtime, psf_path, work):
    """Snapshot the supplied kernel and check the source has not changed."""
    _, source = locations.resolve_input(runtime, psf_path)
    info, _ = fits.inspect_fits(source)
    if info.channels != 1 or info.width != info.height:
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "PSF must be a square single-channel FITS image")
    check_finite(source)
    target = Path(work) / "kernel.fit"
    copyfile(source, target)

    def check_revision():
        if tuple(manager.fingerprint(manager.source_stat(source))) != info.revision:
            raise errors.StorageError("SOURCE_CHANGED", "PSF changed during processing")

    check_revision()
    check_finite(target)
    return target, check_revision


def deconvolve_image(runtime, software, image_path, psf_path, scope_id, alpha, iters, interrupted):
    sb_command(alpha, iters)
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    check_sb_input(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        psf, check_revision = prepare_psf(runtime, psf_path, work) if psf_path else (None, lambda: None)
        result = work / "result.fit"
        # Finish and clean the CLI directory before replacing a previously published result.
        with SirilTemporaryDirectory(prefix="cli-", dir=work) as cli_directory:
            cli_work = Path(cli_directory)
            cli_result = cli_work / "result.fit"
            commands = (*sb_operations(source, psf, alpha, iters), f"save {quote(cli_result.as_posix())}")
            run_script(cli, scope.root, cli_work, commands, checkpoint, timeout=3600, manage_process_tree=True)
            if not cli_result.is_file():
                raise errors.StorageError("SIRIL_OUTPUT_INVALID")
            output, _ = fits.inspect_fits(cli_result)
            check_output(original, output)
            check_finite(cli_result)
            copyfile(cli_result, result)
        checkpoint()
        check_revision()
        return publish_frame(scope, work, result, checkpoint)


def deconvolve_batch(runtime, software, folder_path, psf_path, scope_id, alpha, iters, interrupted):
    from ..batch import process_batch

    sb_command(alpha, iters, psf_path, batch=True)
    source = paths.canonicalize_root(folder_path)
    if not source.is_dir():
        raise errors.StorageError("SOURCE_NOT_FOUND")
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        kernel, check_revision = prepare_psf(runtime, psf_path, Path(directory))
        # Load the snapshotted kernel in the sequence process, before argument parsing.
        command = "seqsb src " + sb_command(alpha, iters).removeprefix("sb ")

        def validate_output(original, output):
            if (original.width, original.height, original.channels) != (output.width, output.height, output.channels):
                raise errors.StorageError("SIRIL_FRAME_INVALID", "Unexpected deconvolution output dimensions")

        def prepare_frame(frame, _info):
            check_sb_input(frame)
            return ()

        def run_single_thread(cli, work, scripts, commands, checkpoint, **options):
            if any(command.startswith("seqsb ") for command in commands):
                frames = sorted(Path(work).glob("src_*.fit"))
                if not frames:
                    raise errors.StorageError("SIRIL_RUN_FAILED", "No staged frame available for PSF loading")
                setup = (f"load {quote(frames[0].as_posix())}", f"makepsf load {quote(kernel.as_posix())}")
            else:
                setup = ()
            return run_script(cli, work, scripts, ("setcpu 1", *setup, *commands), checkpoint,
                              manage_process_tree=True, **options)

        (output,), report = process_batch(runtime, software, source, scope_id, interrupted, command,
            (("folder_result", "dec_"),), prepare_frame=prepare_frame, validate_output=validate_output, validate_file=check_finite,
            group_key=lambda _, info: (info.width, info.height, info.channels),
            before_publish=lambda _completed, _targets: check_revision(), runner=run_single_thread)
        return output, report


DESCRIPTION = "Restore one image or a folder using Split Bregman deconvolution. Invalid output pixels are rejected."
DESCRIPTION_ZH = "使用 Split Bregman 反卷积复原单张图像或文件夹，并拒绝包含无效像素的结果。"
ALIASES = ["sb", "seqsb", "Split Bregman", "Split Bregman 反卷积"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class SplitBregmanNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Split Bregman Deconvolution",
                category=COMMANDS["sb"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="To restore · File path", optional=True,
                        tooltip="Connect one mono or RGB FITS image; use either a file or a folder."),
                    FolderPath.Input("folder_path", display_name="To restore · Folder path", optional=True,
                        tooltip="Connect a folder of images; use either a folder or a file. A PSF file is required for batch processing."),
                    ImagePath.Input("psf_path", display_name="PSF · File path", optional=True,
                        tooltip="Connect a square, single-channel FITS point-spread function. Required for a folder; a single image uses blind estimation when unconnected."),
                    io.Float.Input("alpha", default=DEFAULT_ALPHA, min=MIN_ALPHA, max=100000.0, step=1.0, round=False,
                        display_name="Regularization factor (alpha)", tooltip="Control the deconvolution regularization.\n\nDecrease when noise or ringing is excessive; increase when restoration is too smooth. Lower values apply stronger regularization and may suppress detail; higher values can amplify noise.\n\nSiril defaults to 3000. Zero is unavailable because it produces invalid values."),
                    io.Int.Input("iters", default=DEFAULT_ITERS, min=1, max=100000, display_name="Iterations",
                        tooltip="Set the number of restoration iterations.\n\nIncrease when detail is insufficient; decrease when artifacts or processing time are excessive. More iterations may sharpen further but also amplify noise and ringing. Siril defaults to 1."),
                    cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Restored · File path", tooltip="Restored image for a file input."),
                    FolderPath.Output(id="folder_result", display_name="Restored · Folder path", tooltip="Folder of successfully restored images.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", folder_path="", psf_path="", alpha=DEFAULT_ALPHA, iters=DEFAULT_ITERS,
                    astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            storage = cls.storage()
            scope = cls.result_scope(astrophoto_result_scope, "sb")
            with storage.formal_processing:
                if folder_path:
                    result, report = deconvolve_batch(storage, cls.runtime.processing_bundle.software, folder_path,
                        psf_path, scope, alpha, iters, throw_exception_if_processing_interrupted)
                    return cls.path_output(None, result, ui={"astrophoto_batch": [report]})
                result = deconvolve_image(storage, cls.runtime.processing_bundle.software, image_path, psf_path,
                    scope, alpha, iters, throw_exception_if_processing_interrupted)
                return cls.path_output(result, None)

    return SplitBregmanNode


DEFINITION = NodeDefinition("sb", "AstroPhotoSiril_sb", {
    "display_name": "Split Bregman 反卷积", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待复原 · 文件路径", "tooltip": "连接单张单通道或 RGB FITS 图像，与文件夹输入二选一。"},
        "folder_path": {"name": "待复原 · 文件夹路径", "tooltip": "连接图像文件夹，与文件输入二选一；批量处理必须连接 PSF 文件。"},
        "psf_path": {"name": "PSF · 文件路径", "tooltip": "连接方形单通道 FITS 点扩散函数。文件夹处理必须连接；单张未连接时使用盲估计。"},
        "alpha": {"name": "正则化系数（alpha）", "tooltip": "控制反卷积的正则化强度。\n\n噪声或振铃过强时可降低；复原结果过于平滑时可提高。数值越小正则化越强，可能抑制细节；数值越大可能放大噪声。\n\nSiril 默认值为 3000。零会产生无效数值，因此不可用。"},
        "iters": {"name": "迭代次数", "tooltip": "控制复原迭代的次数。\n\n细节不足时可增加；伪影或处理时间过多时可减少。次数越多可能进一步锐化，也可能放大噪声和振铃。Siril 默认值为 1。"}},
    "outputs": {"0": {"name": "复原结果 · 文件路径", "tooltip": "单张输入的复原结果。"},
                "1": {"name": "复原结果 · 文件夹路径", "tooltip": "批量输入中成功复原的图像文件夹。"}},
}, load_node, {"title": "Split Bregman Deconvolution", "title_zh": "Split Bregman 反卷积",
               "description": DESCRIPTION, "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
