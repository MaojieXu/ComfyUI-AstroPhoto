"""Photometric color calibration of a plate-solved RGB image."""

import math
from pathlib import Path
from sys import float_info

from .._dependencies import errors, locations
from ..node_definition import NodeDefinition
from ..processing import prepare_result, publish_frame, run_script, script_target
from ..session import quote

CATALOGS = ("auto", "nomad", "apass", "gaia", "localgaia")
MAG_MODES = ("auto", "offset", "absolute")


def pcc_arguments(catalog, mag_mode, magnitude, low, high):
    if catalog not in CATALOGS or mag_mode not in MAG_MODES:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    if not all(type(v) in (int, float) and math.isfinite(v) for v in (magnitude, low, high)):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    if not 0.1 <= low <= 10 or not 0.1 <= high <= 10 or (mag_mode == "absolute" and magnitude < 0):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    args = [f"-bgtol={low:.17g},{high:.17g}"]
    if catalog != "auto":
        args.append(f"-catalog={catalog}")
    if mag_mode == "offset":
        args.append(f"-limitmag={magnitude:+.17g}")
    elif mag_mode == "absolute":
        args.append(f"-limitmag={magnitude:.17g}")
    return " ".join(args)


def calibrate(runtime, software, image_path, scope_id, interrupted, *, catalog, mag_mode, magnitude, low, high):
    args = pcc_arguments(catalog, mag_mode, magnitude, low, high)
    _, source = locations.resolve_input(runtime, image_path)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        log = run_script(cli, work, work, ("online", f"load {quote(source.as_posix())}", f"pcc {args}", "save result"), checkpoint, timeout=3600)
        if "Photometric Color Calibration succeeded." not in log:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Photometric color calibration did not complete successfully. " + log[-2500:])
        if catalog == "localgaia" and "Local Gaia catalog is unavailable" in log:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Local Gaia catalog is unavailable; configure the local catalog before using this option.")
        return publish_frame(scope, work, work / "result.fit", checkpoint)


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import ImagePath, SirilNode

    class SirilPCCNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Photometric Color Calibration",
                category=COMMANDS["pcc"].category,
                description="Calibrate a plate-solved RGB image using a star catalog.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[ImagePath.Input("image_path", display_name="To calibrate · File path", tooltip="Connect a plate-solved RGB FITS image with valid WCS."),
                    io.Combo.Input("catalog", options=list(CATALOGS), default="auto", display_name="Star catalog", tooltip="Choose the star catalog.\n\nAuto: let Siril choose.\nNOMAD: use Siril's NOMAD selection.\nAPASS: query APASS.\nGaia: query remote Gaia.\nLocal Gaia: use the locally installed Gaia astrometric catalog.\n\nRemote queries need network access. Local catalogs must be installed in Siril's default location."),
                    io.Combo.Input("mag_mode", options=list(MAG_MODES), default="auto", display_name="Magnitude limit mode", tooltip="Choose how the limiting magnitude is determined.\n\nAuto: calculate it from the field of view.\nOffset: adjust the calculated value.\nAbsolute: use the specified magnitude."),
                    io.Float.Input("magnitude", default=0.0, min=-float_info.max, max=float_info.max, step=0.1, display_name="Magnitude limit", tooltip="Set the offset or absolute limiting magnitude.\n\nHigher limits can include fainter stars but may increase query time. In Auto mode this value is ignored."),
                    io.Float.Input("low", default=2.8, min=0.1, max=10.0, step=0.1, display_name="Background low tolerance (σ)", tooltip="Control the lower background rejection tolerance.\n\nDecrease it to reject more low outliers; increase it to retain more background samples, possibly including outliers."),
                    io.Float.Input("high", default=2.0, min=0.1, max=10.0, step=0.1, display_name="Background high tolerance (σ)", tooltip="Control the upper background rejection tolerance.\n\nDecrease it to reject more high outliers; increase it to retain more background samples, possibly including outliers."), cls.scope_input()],
                outputs=[ImagePath.Output(id="image_result", display_name="Calibrated · File path", tooltip="Path of the photometrically calibrated image.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, catalog="auto", mag_mode="auto", magnitude=0.0, low=2.8, high=2.0, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            with storage.formal_processing:
                result = calibrate(storage, cls.runtime.processing_bundle.software, image_path,
                    cls.result_scope(astrophoto_result_scope, "pcc"), throw_exception_if_processing_interrupted,
                    catalog=catalog, mag_mode=mag_mode, magnitude=magnitude, low=low, high=high)
            return cls.path_output(result)

    return SirilPCCNode


DEFINITION = NodeDefinition("pcc", "AstroPhotoSiril_pcc", {
    "display_name": "测光色彩校准", "description": "利用星表中的恒星校准已完成星空解析的 RGB 图像。",
    "inputs": {
        "image_path": {"name": "待校准 · 文件路径", "tooltip": "连接已完成星空解析、具有有效 WCS 的 RGB FITS 图像。"},
        "catalog": {"name": "星表", "tooltip": "选择测光校准使用的恒星星表。\n\n自动：由 Siril 选择。\nNOMAD：使用 Siril 的 NOMAD 选项。\nAPASS：查询 APASS。\nGaia：查询远程 Gaia。\n本地 Gaia：使用本地 Gaia 天体测量星表。\n\n远程查询需要网络；本地星表须安装在 Siril 默认位置。"},
        "mag_mode": {"name": "极限星等模式", "tooltip": "选择如何确定查询星表的极限星等。\n\n自动：根据视场计算。\n相对调整：调整自动计算值。\n指定值：使用指定星等。"},
        "magnitude": {"name": "极限星等", "tooltip": "设置极限星等的偏移或指定值。\n\n数值较高时通常包含更暗的星点，但查询可能更慢。选择自动模式时忽略此值。"},
        "low": {"name": "背景低值容差 (σ)", "tooltip": "控制背景低值异常的排除范围。\n\n需要排除更多低值异常时可减小；有效背景被排除过多时可增大。数值较小排除更多数据；数值较大可能保留更多异常值。"},
        "high": {"name": "背景高值容差 (σ)", "tooltip": "控制背景高值异常的排除范围。\n\n需要排除更多高值异常时可减小；有效背景被排除过多时可增大。数值较小排除更多数据；数值较大可能保留更多异常值。"},
    }, "outputs": {"0": {"name": "校准结果 · 文件路径", "tooltip": "测光色彩校准后的图像文件路径。"}},
}, load_node, {"id": "pcc", "title": "Photometric Color Calibration", "title_zh": "测光色彩校准", "description": "Calibrate a plate-solved RGB image using a star catalog.", "description_zh": "利用星表中的恒星校准已完成星空解析的 RGB 图像。", "search_aliases": ["pcc", "Photometric Color Calibration", "测光色彩校准"]})
