"""Forward and inverse Siril Fourier transforms for a single image."""

import math
from pathlib import Path
from shutil import copyfile

from .._dependencies import errors, fits, manager, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, run_script, script_target
from ..session import quote
from ..cli import SirilTemporaryDirectory
from ..stretch_common import check_finite

DIRECTIONS = ("forward", "inverse")


def inspect_spectrum(path, expected_type):
    from astropy.io import fits as astrofits

    info, _ = fits.inspect_fits(path)
    check_finite(path)
    with astrofits.open(path, mode="readonly", memmap=False, do_not_scale_image_data=True) as hdus:
        _, hdu = fits.image_hdu(hdus)
        header = hdu.header
        kind = str(header.get("DFTTYPE", "")).strip().upper()
        order = str(header.get("DFTORD", "")).strip().upper()
        if kind != expected_type or order not in {"CENTERED", "REGULAR"}:
            raise errors.StorageError("SIRIL_FRAME_INVALID", "Invalid Fourier spectrum type or layout")
        if expected_type == "SPECTRUM":
            for i in range(1, info.channels + 1):
                norm = header.get(f"DFTNORM{i}")
                if type(norm) not in (int, float) or not math.isfinite(norm) or norm <= 0:
                    raise errors.StorageError("SIRIL_FRAME_INVALID", "Missing or invalid Fourier normalization")
    return info, order


def inspect_pair(modulus, phase):
    a, order_a = inspect_spectrum(modulus, "SPECTRUM")
    b, order_b = inspect_spectrum(phase, "PHASE")
    if (a.width, a.height, a.channels, a.bitpix, order_a) != (b.width, b.height, b.channels, b.bitpix, order_b):
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Fourier modulus and phase do not match")
    return a, b


def _revision(path, info):
    if tuple(manager.fingerprint(manager.source_stat(path))) != info.revision:
        raise errors.StorageError("SOURCE_CHANGED", "Fourier input changed during processing")


def fourier_image(runtime, software, scope_id, direction, image_path, modulus_path, phase_path, interrupted):
    if direction not in DIRECTIONS:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid Fourier direction")
    if direction == "forward":
        if not image_path:
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect an image for the forward transform")
        _, image = locations.resolve_input(runtime, image_path)
        info, _ = fits.inspect_fits(image)
    else:
        if not modulus_path or not phase_path:
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect both modulus and phase")
        _, modulus = locations.resolve_input(runtime, modulus_path)
        _, phase = locations.resolve_input(runtime, phase_path)
        mod_info, phase_info = inspect_pair(modulus, phase)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        with SirilTemporaryDirectory(prefix="cli-", dir=work) as cli_directory:
            cli_work = Path(cli_directory)
            if direction == "forward":
                mod = cli_work / "mod.fit"
                pha = cli_work / "phase.fit"
                commands = ("setext fit", f"load {quote(image.as_posix())}",
                            f"fftd {quote(mod.as_posix())} {quote(pha.as_posix())}")
                run_script(cli, scope.root, cli_work, commands, checkpoint, timeout=3600)
                if not mod.is_file() or not pha.is_file():
                    raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Fourier transform did not produce both files")
                result_info, _ = inspect_pair(mod, pha)
                check_output(info, result_info)
                targets = (scope.output(work, "modulus_result", "modulus.fit"),
                           scope.output(work, "phase_result", "phase.fit"))
                for source, target in zip((mod, pha), targets, strict=True):
                    target.parent.mkdir(parents=True, exist_ok=True)
                    copyfile(source, target)
            else:
                mod, pha = cli_work / "mod.fit", cli_work / "phase.fit"
                copyfile(modulus, mod)
                copyfile(phase, pha)
                _revision(modulus, mod_info)
                _revision(phase, phase_info)
                result = cli_work / "result.fit"
                commands = ("setext fit", f"load {quote(mod.as_posix())}",
                            f"ffti {quote(mod.as_posix())} {quote(pha.as_posix())}",
                            f"save {quote(result.as_posix())}")
                run_script(cli, scope.root, cli_work, commands, checkpoint, timeout=3600)
                if not result.is_file():
                    raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Inverse Fourier transform produced no image")
                result_info, _ = fits.inspect_fits(result)
                check_output(mod_info, result_info)
                check_finite(result)
                target = scope.output(work, "image_result", "result.fit")
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(result, target)
                targets = (target,)
        checkpoint()
        if direction == "forward":
            _revision(image, info)
        else:
            _revision(modulus, mod_info)
            _revision(phase, phase_info)
        scope.publish(work, files=targets)
        if direction == "forward":
            return (scope.output(scope.root, "modulus_result", "modulus.fit"),
                    scope.output(scope.root, "phase_result", "phase.fit"), None)
        return (None, None, scope.output(scope.root, "image_result", "result.fit"))


DESCRIPTION = "Transform one image into Fourier modulus and phase, or reconstruct an image from a matching pair."
DESCRIPTION_ZH = "将单张图像变换为傅里叶幅值与相位，或从匹配的两者重建图像。"
ALIASES = ["fftd", "ffti", "Fourier", "傅里叶变换"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilFourierNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Fourier Transform", category=COMMANDS["fftd"].category,
                description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="Image · File path", optional=True,
                        tooltip="Connect the image to transform in Forward mode."),
                    ImagePath.Input("modulus_path", display_name="Modulus · File path", optional=True,
                        tooltip="Connect a Fourier modulus FITS file in Inverse mode. Pair it with its matching phase."),
                    ImagePath.Input("phase_path", display_name="Phase · File path", optional=True,
                        tooltip="Connect the matching Fourier phase FITS file in Inverse mode. The files must originate from the same transform."),
                    io.Combo.Input("direction", options=list(DIRECTIONS), default="forward", display_name="Direction",
                        tooltip="Choose the transform.\n\nForward: produce Fourier modulus and phase.\nInverse: reconstruct an image from modulus and phase.\n\nFile headers cannot prove common origin; use a matching pair from the same image."),
                    cls.scope_input()],
                outputs=[ImagePath.Output(id="modulus_result", display_name="Modulus · File path", tooltip="Fourier modulus from the forward transform."),
                    ImagePath.Output(id="phase_result", display_name="Phase · File path", tooltip="Fourier phase from the forward transform."),
                    ImagePath.Output(id="image_result", display_name="Reconstructed · File path", tooltip="Reconstructed image from the inverse transform.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", modulus_path="", phase_path="", direction="forward", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            storage = cls.storage()
            with storage.formal_processing:
                result = fourier_image(storage, cls.runtime.processing_bundle.software,
                    cls.result_scope(astrophoto_result_scope, "fft"), direction,
                    image_path, modulus_path, phase_path, throw_exception_if_processing_interrupted)
            return cls.path_output(*result)

    return SirilFourierNode


DEFINITION = NodeDefinition("fftd", "AstroPhotoSiril_fft", {
    "display_name": "傅里叶变换", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "原图 · 文件路径", "tooltip": "正向模式连接待变换图像。"},
        "modulus_path": {"name": "幅值 · 文件路径", "tooltip": "逆向模式连接傅里叶幅值 FITS，并与匹配相位成对使用。"},
        "phase_path": {"name": "相位 · 文件路径", "tooltip": "逆向模式连接傅里叶相位 FITS；必须与幅值来自同一次变换。"},
        "direction": {"name": "变换方向", "tooltip": "选择变换方向。\n\n正向：生成傅里叶幅值和相位。\n逆向：从幅值和相位重建图像。\n\n文件头无法证明两者同源，请使用同一图像生成的匹配文件。"}},
    "outputs": {"0": {"name": "幅值 · 文件路径", "tooltip": "正向变换生成的傅里叶幅值。"},
                "1": {"name": "相位 · 文件路径", "tooltip": "正向变换生成的傅里叶相位。"},
                "2": {"name": "重建结果 · 文件路径", "tooltip": "逆向变换重建的图像。"}},
}, load_node, {"title": "Fourier Transform", "title_zh": "傅里叶变换", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
