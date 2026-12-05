"""Generate a reusable Siril deconvolution point-spread function."""

import math
import shutil
from pathlib import Path

from .._dependencies import errors, fits as frame_io, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, publish_frame, run_script, script_target
from ..session import quote
from ..cli import SirilTemporaryDirectory


MODES = ("stars", "gaussian", "moffat", "disc", "airy", "blind_l0")
DEFAULTS = {"mode": "stars", "symmetric": False, "fwhm": 3.0, "angle": 0.0, "ratio": 1.0,
            "beta": 4.5, "diameter": 100.0, "focal_length": 500.0, "wavelength": 525.0,
            "pixel_size": 4.0, "obstruction": 0.0, "kernel_size": 15, "multiscale": False,
            "regularization": 1 / 3000}
DESCRIPTION = "Estimate a reusable deconvolution PSF from an image or a specified model."
DESCRIPTION_ZH = "根据参考图像或指定模型生成可复用的反卷积点扩散函数。"
HELP = {
    "mode": "Choose how to create the point-spread function.\n\nStars: estimate it from suitable unsaturated stars.\nGaussian, Moffat, Disc, Airy: generate the selected mathematical model.\nBlind L0: estimate it from the image using L0 descent.\n\nSpectral irregularity blind estimation is unavailable because it crashed in the tested Siril version.",
    "symmetric": "Control whether the star-estimated kernel is symmetric.\n\nOn: generate a symmetric kernel.\nOff: allow an asymmetric kernel.\n\nOnly used when estimating from stars.",
    "fwhm": "Control the model's full width at half maximum in pixels; for a disc this sets its diameter.\n\nIncrease for broader stars; decrease for narrower stars. An incorrect width can produce inadequate correction or artifacts.\n\nUsed for Gaussian, Moffat and disc. Siril accepts values greater than 0 and at most 100.",
    "angle": "Control the angle in degrees of an elliptical Gaussian or Moffat kernel.\n\nAdjust it to match the direction of the observed blur.\n\nUsed for Gaussian and Moffat; Siril accepts values greater than -360 and at most 360.",
    "ratio": "Control the axis ratio of an elliptical Gaussian or Moffat kernel.\n\nUse 1 for a circular model; increase it for a more elongated shape.\n\nUsed for Gaussian and Moffat; Siril accepts 1–5.",
    "beta": "Control the shape of the Moffat model.\n\nAdjust it to fit the observed star profile.\n\nOnly used for Moffat; Siril accepts values greater than 0 and at most 10.",
    "diameter": "Set the telescope aperture diameter for the Airy model, in millimeters.\n\nUse the aperture of the imaging system.\n\nOnly used for Airy; Siril accepts values greater than 0 and at most 5000.",
    "focal_length": "Set the telescope focal length for the Airy model, in millimeters.\n\nUse the effective imaging focal length.\n\nOnly used for Airy; Siril accepts values greater than 0 and at most 60000.",
    "wavelength": "Set the wavelength for the Airy model, in nanometers.\n\nUse the wavelength appropriate to the observed signal.\n\nOnly used for Airy; Siril accepts 100–30000.",
    "pixel_size": "Set the sensor pixel size for the Airy model, in micrometers.\n\nUse the effective pixel size of the input image.\n\nOnly used for Airy; Siril accepts 1–30.",
    "obstruction": "Set the Airy model's central obstruction as a percentage of aperture area.\n\nUse the obstruction of the imaging system; use 0 for no obstruction.\n\nOnly used for Airy; Siril accepts values from 0 up to but excluding 100.",
    "kernel_size": "Set the kernel width and height in pixels.\n\nA larger kernel covers more of the model but can cost more computation.\n\nUsed for manual and blind estimation; it must be odd, at least 3, and no larger than either input image dimension. Star estimation chooses its size automatically.",
    "multiscale": "Control multiscale L0 blind estimation.\n\nOn: estimate at multiple scales.\nOff: use the ordinary L0 estimation.\n\nOnly used for blind L0 estimation.",
    "regularization": "Control the regularization constant for blind L0 estimation.\n\nAdjust it when the estimated kernel does not describe the image well; effects depend on the source.\n\nOnly used for blind L0; Siril accepts 0–100000.",
}
HELP_ZH = {
    "mode": "选择点扩散函数的生成方式。\n\n星点估计：从合适的未饱和星点估计。\n高斯、Moffat、圆盘、艾里斑：生成对应的数学模型。\n盲估计 L0：从图像使用 L0 下降法估计。\n\n测试的 Siril 版本在光谱不规则性盲估计中发生崩溃，该方法暂不可用。",
    "symmetric": "控制星点估计的核是否对称。\n\n开启：生成对称核。\n关闭：允许生成非对称核。\n\n仅星点估计时使用。",
    "fwhm": "控制模型的半高全宽，单位为像素；圆盘模型中此值表示直径。\n\n星点较宽时可增大，较窄时可减小；宽度不匹配可能导致修正不足或出现伪影。\n\n高斯、Moffat 和圆盘模式使用。Siril 接受大于 0 且不超过 100 的值。",
    "angle": "控制椭圆高斯或 Moffat 核的角度，单位为度。\n\n根据图像中模糊的方向调整。\n\n仅高斯和 Moffat 使用；Siril 接受大于 -360 且不超过 360 的值。",
    "ratio": "控制椭圆高斯或 Moffat 核的轴比。\n\n1 表示圆形；增大时形状更细长。\n\n仅高斯和 Moffat 使用；Siril 接受 1–5。",
    "beta": "控制 Moffat 模型的形状。\n\n根据实际星点轮廓调整。\n\n仅 Moffat 使用；Siril 接受大于 0 且不超过 10 的值。",
    "diameter": "设置艾里斑模型的望远镜口径，单位为毫米。\n\n使用拍摄系统的口径。\n\n仅艾里斑使用；Siril 接受大于 0 且不超过 5000 的值。",
    "focal_length": "设置艾里斑模型的望远镜焦距，单位为毫米。\n\n使用拍摄时的有效焦距。\n\n仅艾里斑使用；Siril 接受大于 0 且不超过 60000 的值。",
    "wavelength": "设置艾里斑模型的波长，单位为纳米。\n\n使用与观测信号相符的波长。\n\n仅艾里斑使用；Siril 接受 100–30000。",
    "pixel_size": "设置艾里斑模型的传感器像素尺寸，单位为微米。\n\n使用输入图像的有效像素尺寸。\n\n仅艾里斑使用；Siril 接受 1–30。",
    "obstruction": "设置艾里斑模型的中央遮挡，按口径面积百分比表示。\n\n使用拍摄系统的遮挡比例；无遮挡时使用 0。\n\n仅艾里斑使用；Siril 接受 0 到小于 100 的值。",
    "kernel_size": "设置核的宽度和高度，单位为像素。\n\n较大的核覆盖更多模型范围，但可能增加计算量。\n\n手动和盲估计模式使用；必须为不小于 3 的奇数，且不能超过输入图像的任一边长。星点估计自动决定尺寸。",
    "multiscale": "控制盲估计 L0 是否使用多尺度。\n\n开启：使用多尺度估计。\n关闭：使用普通 L0 估计。\n\n仅盲估计 L0 使用。",
    "regularization": "控制盲估计 L0 的正则化常数。\n\n估计核不能较好描述图像时可调整；效果取决于输入图像。\n\n仅盲估计 L0 使用；Siril 接受 0–100000。",
}


def psf_command(*, mode="stars", symmetric=False, fwhm=3.0, angle=0.0, ratio=1.0, beta=4.5,
                diameter=100.0, focal_length=500.0, wavelength=525.0, pixel_size=4.0,
                obstruction=0.0, kernel_size=15, multiscale=False, regularization=1 / 3000,
                image_size=None):
    if mode not in MODES:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a supported PSF method.")
    def number(name, value, minimum, maximum, *, open_min=False, open_max=False):
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
                or (value <= minimum if open_min else value < minimum)
                or (value >= maximum if open_max else value > maximum)):
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", f"Invalid {name} for PSF generation.")
        return format(value, ".17g")

    if mode == "stars":
        if type(symmetric) is not bool:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid symmetry setting.")
        return "makepsf stars" + (" -sym" if symmetric else "") + " -savepsf=kernel.fit"
    if (type(kernel_size) is not int or kernel_size < 3 or not kernel_size % 2
            or (image_size is not None and kernel_size > min(image_size))):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Kernel size must be odd and fit inside the image.")
    if mode == "blind_l0":
        if type(multiscale) is not bool:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid multiscale setting.")
        lam = number("regularization", regularization, 0, 100000)
        return f"makepsf blind -l0{' -multiscale' if multiscale else ''} -lambda={lam} -ks={kernel_size} -savepsf=kernel.fit"
    args = ["makepsf", "manual", f"-{mode}"]
    if mode in ("gaussian", "moffat", "disc"):
        args.append("-fwhm=" + number("FWHM", fwhm, 0, 100, open_min=True))
    if mode in ("gaussian", "moffat"):
        args.extend(("-angle=" + number("angle", angle, -360, 360, open_min=True),
                     "-ratio=" + number("ratio", ratio, 1, 5)))
    if mode == "moffat":
        args.append("-beta=" + number("beta", beta, 0, 10, open_min=True))
    if mode == "airy":
        args.extend(("-dia=" + number("diameter", diameter, 0, 5000, open_min=True),
                     "-fl=" + number("focal length", focal_length, 0, 60000, open_min=True),
                     "-wl=" + number("wavelength", wavelength, 100, 30000),
                     "-pixelsize=" + number("pixel size", pixel_size, 1, 30),
                     "-obstruct=" + number("obstruction", obstruction, 0, 100, open_max=True)))
    return " ".join((*args, f"-ks={kernel_size}", "-savepsf=kernel.fit"))


def validate_psf(path):
    import numpy as np
    from astropy.io import fits
    try:
        with fits.open(path, memmap=False) as hdus:
            _, hdu = frame_io.image_hdu(hdus)
            pixels = hdu.data
            if (pixels is None or pixels.ndim != 2 or pixels.shape[0] != pixels.shape[1]
                    or not np.isfinite(pixels).all() or not np.isfinite(pixels.sum(dtype=np.float64))
                    or pixels.sum(dtype=np.float64) <= 0):
                raise errors.StorageError("SIRIL_OUTPUT_INVALID", "The PSF must be a finite square image with positive sum.")
    except (OSError, ValueError, TypeError) as exc:
        raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Siril did not produce a readable PSF.") from exc


def generate_psf(runtime, software, image_path, scope_id, interrupted, **values):
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = frame_io.inspect_fits(source)
    if info.channels not in (1, 3):
        raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Use a monochrome or RGB reference image.")
    command = psf_command(image_size=(info.width, info.height), **values)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        # Finish and clean up Siril's working directory before committing. On
        # Windows a delayed CLI handle can otherwise turn a successful publish
        # into a failed node response during temporary-directory cleanup.
        with SirilTemporaryDirectory(prefix="psf-cli-", dir=work) as cli_directory:
            cli_work = Path(cli_directory)
            produced = cli_work / "kernel.fit"
            command = command.replace("-savepsf=kernel.fit", quote(f"-savepsf={produced.as_posix()}"))
            # Siril may initialize Python asynchronously in its -d directory.
            # Keep that cwd at the durable node scope, while its output and
            # script remain isolated and are cleaned before publication.
            run_script(cli, scope.root, cli_work, (f"load {quote(source.as_posix())}", command), checkpoint, timeout=3600)
            validate_psf(produced)
            result = work / "kernel.fit"
            shutil.copyfile(produced, result)
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class GeneratePSFNode(SirilNode):
        @classmethod
        def define_schema(cls):
            specs = (
                ("fwhm", "FWHM (px)", 0, 100), ("angle", "Angle (°)", -360, 360),
                ("ratio", "Axis ratio", 1, 5), ("beta", "Moffat beta", 0, 10),
                ("diameter", "Aperture (mm)", 0, 5000), ("focal_length", "Focal length (mm)", 0, 60000),
                ("wavelength", "Wavelength (nm)", 100, 30000), ("pixel_size", "Pixel size (µm)", 1, 30),
                ("obstruction", "Central obstruction (%)", 0, 100),
                ("regularization", "L0 regularization", 0, 100000),
            )
            fields = [io.Combo.Input("mode", options=list(MODES), default=DEFAULTS["mode"], display_name="PSF method", tooltip=HELP["mode"]),
                      io.Boolean.Input("symmetric", default=DEFAULTS["symmetric"], display_name="Symmetric star kernel", tooltip=HELP["symmetric"])]
            fields.extend(io.Float.Input(key, default=DEFAULTS[key], min=minimum, max=maximum, step=0.01,
                                         round=False, display_name=label, tooltip=HELP[key])
                          for key, label, minimum, maximum in specs)
            fields.extend((io.Int.Input("kernel_size", default=15, min=3, max=2147483647, display_name="Kernel size (px)", tooltip=HELP["kernel_size"]),
                           io.Boolean.Input("multiscale", default=False, display_name="Multiscale L0", tooltip=HELP["multiscale"]), cls.scope_input()))
            return io.Schema(node_id=DEFINITION.node_id, display_name="Generate Point Spread Function", category=COMMANDS["makepsf"].category,
                description=DESCRIPTION, search_aliases=["makepsf", "PSF", "点扩散函数生成"],
                inputs=[ImagePath.Input("image_path", display_name="Reference image · File path", tooltip="Connect the monochrome or RGB image for which the PSF is generated."), *fields],
                outputs=[ImagePath.Output(id="output_path", display_name="PSF · File path", tooltip="Generated PSF FITS file for a deconvolution node.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, astrophoto_result_scope="", **values):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = generate_psf(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "makepsf"), throw_exception_if_processing_interrupted, **values)
            return cls.path_output(result)

    return GeneratePSFNode


LABELS_ZH = {"mode": "生成方式", "symmetric": "对称星点核", "fwhm": "半高全宽（像素）", "angle": "角度（°）",
             "ratio": "轴比", "beta": "Moffat β", "diameter": "口径（毫米）", "focal_length": "焦距（毫米）",
             "wavelength": "波长（纳米）", "pixel_size": "像素尺寸（微米）", "obstruction": "中央遮挡（%）",
             "kernel_size": "核尺寸（像素）", "multiscale": "多尺度 L0", "regularization": "L0 正则化常数"}
DEFINITION = NodeDefinition("makepsf", "AstroPhotoSiril_makepsf", {
    "display_name": "点扩散函数生成", "description": DESCRIPTION_ZH,
    "inputs": {"image_path": {"name": "参考图像 · 文件路径", "tooltip": "连接需要生成 PSF 的单色或 RGB 参考图像。"},
               **{key: {"name": name, "tooltip": HELP_ZH[key]} for key, name in LABELS_ZH.items()}},
    "outputs": {"0": {"name": "PSF · 文件路径", "tooltip": "生成的 PSF FITS 文件，可连接反卷积节点。"}},
}, load_node, {"id": "makepsf", "title": "Generate Point Spread Function", "title_zh": "点扩散函数生成",
               "description": DESCRIPTION, "description_zh": DESCRIPTION_ZH, "usage": "", "requires": [],
               "search_aliases": ["makepsf", "PSF", "点扩散函数生成"]})
