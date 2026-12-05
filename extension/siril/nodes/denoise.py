"""Siril NL-Bayes denoising of a single FITS image."""

import math
import struct
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import check_output, prepare_result, publish_frame, run_script, script_target
from ..session import quote
from ..stretch_common import check_finite

MODES = ("standard", "vst", "da3d", "sos")
MIN_FLOAT32 = 1.401298464324817e-45
MAX_RHO_FLOAT32 = 0.9999999403953552
# Headless Siril 1.4.5 attempts to copy a GUI backup even after successful load.
DENOISE_DIAGNOSTICS = ("error: no suitable data in src fits",)


def _float32(value):
    try:
        return struct.unpack('f', struct.pack('f', value))[0]
    except (OverflowError, struct.error):
        return math.inf


def denoise_command(cosmetic=True, modulation=1., mode="standard", iterations=2, rho=.2, independent=False):
    if (type(cosmetic) is not bool or type(independent) is not bool or mode not in MODES
            or type(modulation) not in (int, float) or not math.isfinite(modulation)
            or not 0 < _float32(modulation) <= 1):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid denoise settings")
    args = ["denoise"]
    if not cosmetic:
        args.append("-nocosmetic")
    args.append(f"-mod={modulation:.17g}")
    if mode == "sos":
        if (type(iterations) is not int or not 1 <= iterations <= 2147483647
                or type(rho) not in (int, float) or not math.isfinite(rho) or not 0 < _float32(rho) < 1):
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid SOS iterations or rho")
        args.extend((f"-sos={iterations}", f"-rho={rho:.17g}"))
    elif mode != "standard":
        args.append(f"-{mode}")
    if independent:
        args.append("-indep")
    return " ".join(args)


def denoise_image(runtime, software, image_path, scope_id, cosmetic, modulation, mode, iterations, rho, independent, interrupted):
    command = denoise_command(cosmetic, modulation, mode, iterations, rho, independent)
    _, source = locations.resolve_input(runtime, image_path)
    original, _ = fits.inspect_fits(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        run_script(cli, work, work, (f"load {quote(source.as_posix())}", command, "save result"), checkpoint,
                   timeout=3600, expected_diagnostics=DENOISE_DIAGNOSTICS)
        result = work / "result.fit"
        if not result.is_file():
            raise errors.StorageError("SIRIL_OUTPUT_INVALID", "Siril did not produce a denoised image")
        output, _ = fits.inspect_fits(result)
        check_output(original, output)
        check_finite(result)
        return publish_frame(scope, work, result, checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class DenoiseNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="NL-Bayes Denoise", category=COMMANDS["denoise"].category,
                description="Denoise an image with NL-Bayes and optional processing modes. Preview and processing may take time.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To denoise · File path", tooltip="Connect a monochrome or demosaiced RGB FITS image."),
                    io.Boolean.Input("cosmetic", default=True, display_name="Repair bad pixels first", tooltip="Control whether Siril removes salt-and-pepper pixels before denoising.\n\nOn: use when defects have not been corrected.\nOff: use when bad pixels were already corrected earlier."),
                    io.Float.Input("modulation", default=1., min=MIN_FLOAT32, max=1., step=.01, round=False, display_name="Denoised blend", tooltip="Control how much denoised data is mixed with the input.\n\nIncrease when more noise reduction is needed; decrease if details are overly smoothed. Smaller values retain more input; larger values use more denoised data.\n\nSiril requires a value greater than 0 and at most 1; its default is 1."),
                    io.Combo.Input("mode", options=list(MODES), default="standard", display_name="Denoise mode", tooltip="Choose the denoising mode.\n\nStandard: NL-Bayes for typical images.\nVST: for photon-limited images with Poisson-like noise.\nDA3D: add a final detail-refinement stage at additional cost.\nSOS: iterative boosting, which may reduce background artifacts but takes longer.\n\nThese modes are mutually exclusive."),
                    io.Int.Input("iterations", default=2, min=1, max=2147483647, display_name="SOS iterations", tooltip="Set the number of SOS iterations.\n\nIncrease when additional iterations improve residual artifacts; reduce to shorten processing. More iterations take longer and may not improve every image.\n\nOnly used in SOS mode; 1 performs no boosting. 2 is the AstroPhoto initial value."),
                    io.Float.Input("rho", default=.2, min=MIN_FLOAT32, max=MAX_RHO_FLOAT32, step=.01, round=False, display_name="SOS feedback", tooltip="Control how much noisy input is added between SOS iterations.\n\nAdjust to compare the effect on residual noise and image detail. A larger value feeds in more noisy input; results depend on the image.\n\nOnly used in SOS mode; Siril requires a value strictly between 0 and 1 and defaults to 0.2."),
                    io.Boolean.Input("independent", default=False, display_name="Separate color channels", tooltip="Control whether RGB channels are denoised independently.\n\nOn: try when blocky colored artifacts appear; processing is slower.\nOff: process color jointly.\n\nIgnored for monochrome input."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Denoised · File path", tooltip="Path of the denoised FITS image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, cosmetic=True, modulation=1., mode="standard", iterations=2, rho=.2, independent=False, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = denoise_image(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "denoise"), cosmetic, modulation, mode, iterations, rho,
                    independent, throw_exception_if_processing_interrupted)
            return cls.path_output(result)

    return DenoiseNode


DEFINITION = NodeDefinition("denoise", "AstroPhotoSiril_denoise", {
    "display_name": "非局部贝叶斯降噪", "description": "使用 NL-Bayes 对图像降噪；处理和预览可能需要较长时间。",
    "inputs": {"image_path": {"name": "待降噪 · 文件路径", "tooltip": "连接单通道或已去马赛克的 RGB FITS 图像。"},
        "cosmetic": {"name": "先修复坏像素", "tooltip": "控制降噪前是否修复椒盐坏像素。\n\n开启：尚未修复坏像素时使用。\n关闭：此前已修复坏像素时使用。"},
        "modulation": {"name": "降噪结果混合", "tooltip": "控制降噪结果与输入图像的混合比例。\n\n噪声仍明显时可提高；细节过度平滑时可降低。数值较小保留更多输入，较大使用更多降噪结果。\n\nSiril 要求大于 0 且不大于 1，默认值为 1。"},
        "mode": {"name": "降噪模式", "tooltip": "选择降噪模式。\n\n普通：对一般图像使用 NL-Bayes。\nVST：适合光子不足、噪声近似泊松分布的图像。\nDA3D：增加末端细节精炼，耗时更长。\nSOS：迭代增强，可能减少背景伪影，但耗时更长。\n\n这些模式互斥。"},
        "iterations": {"name": "SOS 迭代次数", "tooltip": "控制 SOS 的迭代次数。\n\n多次迭代能改善残留伪影时可提高；需要缩短处理时间时可降低。迭代越多耗时越长，不保证所有图像效果更好。\n\n仅 SOS 模式可用；1 不执行增强，2 是 AstroPhoto 初始值。"},
        "rho": {"name": "SOS 反馈量", "tooltip": "控制 SOS 迭代之间加入的带噪输入量。\n\n可调整后比较噪声残留和细节。数值越大加入的带噪输入越多，实际效果取决于图像。\n\n仅 SOS 模式可用；Siril 要求严格大于 0 且小于 1，默认 0.2。"},
        "independent": {"name": "分开处理彩色通道", "tooltip": "控制是否独立降噪 RGB 通道。\n\n开启：出现彩色块状伪影时尝试，处理较慢。\n关闭：联合处理彩色通道。\n\n单通道图像忽略此选项。"}},
    "outputs": {"0": {"name": "降噪结果 · 文件路径", "tooltip": "降噪后的 FITS 图像路径。"}},
}, load_node, {"id": "denoise", "title": "NL-Bayes Denoise", "title_zh": "非局部贝叶斯降噪",
               "description": "Denoise an image with NL-Bayes.", "description_zh": "使用 NL-Bayes 对图像降噪。",
               "search_aliases": ["denoise", "NL-Bayes", "非局部贝叶斯降噪"]})
