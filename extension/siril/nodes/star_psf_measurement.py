"""Measure a selected star's fitted PSF in a single FITS image."""

import json
import math
import re
from pathlib import Path

from .._dependencies import errors, fits, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote

NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def parse_psf(log):
    """Read the C-locale CLI's rounded fit fields, retaining its FWHM unit."""
    if "PSF fit Result" not in log and "PSF photometry Result" not in log:
        raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a star fit.")
    matches = [re.search(rf"\bFWHM{axis}=({NUMBER})(px|\")", log) for axis in ("x", "y")]
    peak = re.search(rf"\bA=({NUMBER})", log)
    snr = re.search(rf"\bSNR=({NUMBER})dB", log)
    if any(match is None for match in (*matches, peak, snr)):
        raise errors.StorageError("SIRIL_RUN_FAILED", "The star fit is missing required measurements.")
    if matches[0][2] != matches[1][2]:
        raise errors.StorageError("SIRIL_RUN_FAILED", "The star fit returned inconsistent FWHM units.")
    x, y, amplitude, ratio = float(matches[0][1]), float(matches[1][1]), float(peak[1]), float(snr[1])
    if not all(math.isfinite(value) for value in (x, y, amplitude, ratio)) or min(x, y, amplitude) <= 0:
        raise errors.StorageError("SIRIL_RUN_FAILED", "The selected area did not yield a usable star fit.")
    return x, y, "px" if matches[0][2] == "px" else "arcsec", amplitude, ratio


def validate_region(rectangle, info, channel):
    if not isinstance(rectangle, (tuple, list)) or len(rectangle) != 4 or any(type(value) is not int for value in rectangle):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a rectangular region around a star.")
    x, y, width, height = rectangle
    if (x < 0 or y < 0 or not 0 < width <= 300 or not 0 < height <= 300
            or x + width > info.width or y + height > info.height):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "The selected region must fit inside the image and be at most 300 by 300 pixels.")
    if type(channel) is not int or not 0 <= channel < info.channels:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a channel available in the image.")
    return x, y, width, height


def measure(runtime, software, image_path, scope_id, rectangle, channel, interrupted):
    _, source = locations.resolve_input(runtime, image_path)
    info, _ = fits.inspect_fits(source)
    x, y, width, height = validate_region(rectangle, info, channel)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        orientation = ("mirrorx -bottomup",) if dict(info.metadata).get("ROWORDER", "").strip().upper() == "TOP-DOWN" else ()
        commands = (f"load {quote(source.as_posix())}", *orientation, f"boxselect {x} {y} {width} {height}", f"psf {channel}")
        log = run_script(cli, work, work, commands, checkpoint, timeout=3600)
        result = parse_psf(log)
        checkpoint()
        return result


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class StarPSFMeasurementNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Star PSF Measurement", category=COMMANDS["psf"].category,
                description="Fit one selected star and report approximate FWHM, peak and signal-to-noise values.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To measure · File path", tooltip="Connect the image containing the star. Select a single isolated star."),
                        io.Custom("ASTRO_CROP_RECT").Input("rectangle", display_name="Star region", tooltip="Select a region around one isolated star. The region must fit the image and be at most 300 by 300 pixels."),
                        io.Combo.Input("channel", options=["0", "1", "2"], default="0", display_name="Image channel", tooltip="Choose the channel for the fit.\n\n0: monochrome or red.\n1: green.\n2: blue.\n\nA monochrome image only has channel 0."), cls.scope_input()],
                outputs=[io.Float.Output(id="fwhm_x", display_name="FWHM X", tooltip="Rounded horizontal FWHM. Use the unit output to distinguish pixels and arcseconds."),
                         io.Float.Output(id="fwhm_y", display_name="FWHM Y", tooltip="Rounded vertical FWHM. Use the unit output to distinguish pixels and arcseconds."),
                         io.String.Output(id="unit", display_name="FWHM unit", tooltip="px or arcsec. Siril uses image metadata to select the unit."),
                         io.Float.Output(id="peak", display_name="Fitted peak", tooltip="Rounded fitted peak amplitude. A positive fit does not guarantee that the selected feature is a real star."),
                         io.Float.Output(id="snr", display_name="Signal-to-noise (dB)", tooltip="Rounded fitted signal-to-noise ratio. Noise can still be fitted as a false star.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, rectangle, channel="0", astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            try:
                selection = json.loads(rectangle)
                layer = int(channel)
            except (TypeError, ValueError) as exc:
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Select a star region and channel.") from exc
            storage = cls.storage()
            with storage.formal_processing:
                result = measure(storage, cls.runtime.processing_bundle.software, image_path,
                                 cls.result_scope(astrophoto_result_scope, "star_psf"), selection, layer, throw_exception_if_processing_interrupted)
            return io.NodeOutput(*result)

    return StarPSFMeasurementNode


DEFINITION = NodeDefinition("psf", "AstroPhotoSiril_star_psf", {
    "display_name": "星点 PSF 测量", "description": "拟合选定星点并输出近似半高全宽、峰值及信噪比。",
    "inputs": {"image_path": {"name": "待测量 · 文件路径", "tooltip": "连接包含星点的图像，并选择一颗孤立星点。"},
               "rectangle": {"name": "星点区域", "tooltip": "选择一颗孤立星点周围的区域。区域必须位于图像内，宽高均不得超过 300 像素。"},
               "channel": {"name": "图像通道", "tooltip": "选择用于拟合的图像通道。\n\n0：单通道或红色。\n1：绿色。\n2：蓝色。\n\n单通道图像只能选择 0。"}},
    "outputs": {"0": {"name": "水平 FWHM", "tooltip": "四舍五入后的水平半高全宽，单位由 FWHM 单位输出给出。"},
                "1": {"name": "垂直 FWHM", "tooltip": "四舍五入后的垂直半高全宽，单位由 FWHM 单位输出给出。"},
                "2": {"name": "FWHM 单位", "tooltip": "px 表示像素，arcsec 表示角秒；Siril 按图像元数据选择单位。"},
                "3": {"name": "拟合峰值", "tooltip": "四舍五入后的拟合峰值；峰值为正不保证所选特征是真实星点。"},
                "4": {"name": "信噪比（dB）", "tooltip": "四舍五入后的拟合信噪比；噪声也可能被拟合成虚假星点。"}},
}, load_node, {"id": "star_psf", "title": "Star PSF Measurement", "title_zh": "星点 PSF 测量", "description": "Fit a selected star and report approximate measurements.", "description_zh": "拟合选定星点并输出近似测量值。", "search_aliases": ["psf", "star FWHM", "星点 PSF 测量"]})
