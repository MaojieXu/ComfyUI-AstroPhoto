"""Siril business node for calibration."""

import math
import shutil
from pathlib import Path

from .._dependencies import errors, paths, locations
from ..node_definition import NodeDefinition
from ..processing import edit_sequence, prepare_result, publish_frame, run_script, script_target
from ..session import quote

CORRECTIONS = ("Off", "Dark", "Bad pixel map")
DARK_OPTIMIZATIONS = ("Off", "Auto", "Exposure")


def calibrate_images(
    runtime, software, source_path, scope_id, batch, interrupted, *, calibration=None, bias_level="", calibration_options=None
):
    calibration_args = " ".join(
        quote(f"-{name}={paths.checked_path(path).as_posix()}") for name, path in (calibration or {}).items() if path
    )
    if bias_level:
        if not isinstance(bias_level, str) or any(ord(char) < 32 or ord(char) == 127 for char in bias_level):
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS")
        calibration_args += " " + quote("-bias=" + (bias_level if bias_level.startswith("=") else "=" + bias_level))
    options = calibration_options or {}
    if options.get("correction") == "Dark":
        calibration_args += " -cc=dark"
        if options.get("cold_sigma"):
            calibration_args += " " + " ".join(format(float(options[key]), ".17g") for key in ("cold_sigma", "hot_sigma"))
    elif options.get("correction") == "Bad pixel map":
        calibration_args += " -cc=bpm " + quote(paths.checked_path(options["bad_pixel_map"]).as_posix())
    for name in ("cfa", "debayer", "equalize_cfa", "fix_xtrans"):
        if options.get(name) and (name != "cfa" or options.get("correction") != "Off"):
            calibration_args += " -" + name
    if options.get("dark_optimization") in {"Auto", "Exposure"}:
        calibration_args += " -opt" + ("=exp" if options["dark_optimization"] == "Exposure" else "")
    if batch:
        return edit_sequence(runtime, software, source_path, scope_id, f"calibrate src {calibration_args} -prefix=cc_", interrupted)
    _, source = locations.resolve_input(runtime, source_path)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        input_file = work / ("input" + source.suffix)
        shutil.copyfile(source, input_file)
        run_script(
            cli, work, work, (f"calibrate_single {quote(input_file.name)} {calibration_args} -prefix=out_",), checkpoint, timeout=3600
        )
        matches = list(work.glob("out_input.*"))
        if len(matches) != 1:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce exactly one calibrated image")
        return publish_frame(scope, work, matches[0], checkpoint)


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode, StorageError

    class SirilCalibrationNode(SirilNode):
        command = COMMANDS["calibrate"]

        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name="Calibrate Images",
                category=COMMANDS["calibrate"].category,
                description="Calibrates images using bias, dark and flat given in argument.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[
                    ImagePath.Input("image_path", display_name="To calibrate · File path", optional=True, tooltip='Connect a single image to calibrate.\n\nConnect exactly one of this input and the folder input.'),
                    FolderPath.Input(
                        "folder_path", display_name="To calibrate · Folder path", optional=True, tooltip='Connect a folder of images to calibrate.\n\nConnect exactly one of this input and the file input.'
                    ),
                    ImagePath.Input(
                        "bias",
                        display_name="Bias · File path",
                        optional=True,
                        tooltip='Connect a matching master bias to subtract bias signal.\n\nRequired for dark optimization unless a bias value or expression is supplied. Do not use both.',
                    ),
                    ImagePath.Input(
                        "dark", display_name="Dark · File path", optional=True, tooltip='Connect a matching master dark to subtract dark signal.\n\nRequired for dark-based bad pixel correction and dark optimization.'
                    ),
                    ImagePath.Input(
                        "flat", display_name="Flat · File path", optional=True, tooltip='Connect a matching master flat to correct vignetting and dust shadows.\n\nRequired when equalizing CFA flat channels.'
                    ),
                    ImagePath.Input(
                        "bad_pixel_map",
                        display_name="Bad pixel map · File path",
                        optional=True,
                        tooltip='Connect a bad pixel map identifying pixels to repair.\n\nRequired when Bad pixel correction is set to Bad pixel map.',
                    ),
                    io.String.Input(
                        "bias_level",
                        display_name="Bias value or expression",
                        default="",
                        tooltip='Enter a uniform bias value or expression when it is known and no master bias is used.\n\nA value such as 256 or expression such as 64*$OFFSET may be entered. Do not connect a bias frame at the same time.',
                    ),
                    io.Combo.Input(
                        "correction",
                        options=list(CORRECTIONS),
                        default=CORRECTIONS[0],
                        display_name="Bad pixel correction",
                        tooltip='Choose how bad pixels are repaired.\n\nOff: do not repair bad pixels.\nDark: detect bad pixels from the connected master dark; thresholds apply.\nBad pixel map: repair pixels specified in the connected map.\n\nDark and Bad pixel map require the corresponding input.',
                    ),
                    io.String.Input(
                        "cold_sigma",
                        default="",
                        display_name="Cold threshold (σ)",
                        tooltip='Control sensitivity to dark bad pixels, in σ.\n\nIf dark defects remain, try lowering it; if valid detail is repaired, try raising it. Lower values detect more candidates but may repair detail; higher values may miss defects.\n\nOnly available for Dark correction. 0 disables cold correction. Enter both thresholds or leave both blank for Siril defaults.',
                    ),
                    io.String.Input(
                        "hot_sigma",
                        default="",
                        display_name="Hot threshold (σ)",
                        tooltip='Control sensitivity to bright bad pixels, in σ.\n\nIf bright defects remain, try lowering it; if stars or bright detail are repaired, try raising it. Lower values detect more candidates but may repair stars; higher values may miss defects.\n\nOnly available for Dark correction. 0 disables hot correction. Enter both thresholds or leave both blank for Siril defaults, including a hot threshold of 3.',
                    ),
                    io.Boolean.Input(
                        "cfa", default=False, display_name="CFA correction", tooltip='Control whether bad pixel correction respects the CFA pattern.\n\nOn: use for undebayered CFA images.\nOff: apply ordinary correction.\n\nUnavailable when bad pixel correction is Off.'
                    ),
                    io.Boolean.Input("debayer", default=False, display_name="Debayer", tooltip='Control whether CFA images are demosaiced after calibration.\n\nOn: produce a color image after calibration.\nOff: retain undebayered data for later CFA Drizzle.'),
                    io.Boolean.Input(
                        "equalize_cfa",
                        default=False,
                        display_name="Equalize CFA flat",
                        tooltip='Control whether CFA master-flat channel means are equalized.\n\nOn: reduce color casts caused by unequal flat channels.\nOff: use the flat without equalization.\n\nRequires a matching master flat.',
                    ),
                    io.Boolean.Input(
                        "fix_xtrans",
                        default=False,
                        display_name="Fix X-Trans",
                        tooltip='Control correction of the autofocus pixel pattern in X-Trans dark and bias frames.\n\nOn: use for affected Fujifilm X-Trans data.\nOff: do not apply this correction.',
                    ),
                    io.Combo.Input(
                        "dark_optimization",
                        options=list(DARK_OPTIMIZATIONS),
                        default=DARK_OPTIMIZATIONS[0],
                        display_name="Dark optimization",
                        tooltip='Choose how the master dark is scaled before subtraction.\n\nOff: do not scale.\nAuto: estimate a coefficient.\nExposure: calculate the coefficient from exposure times.\n\nAuto and Exposure require a master dark and a bias frame or bias value.',
                    ),
                    cls.scope_input(),
                ],
                outputs=[
                    ImagePath.Output(id="image_result", display_name="Calibrated · File path", tooltip="Path of the calibrated image; available for a file input."),
                    FolderPath.Output(id="folder_result", display_name="Calibrated · Folder path", tooltip="Folder containing calibrated images; available for a folder input."),
                ],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(
            cls,
            image_path="",
            folder_path="",
            bias="",
            dark="",
            flat="",
            bad_pixel_map="",
            bias_level="",
            correction=CORRECTIONS[0],
            cold_sigma="",
            hot_sigma="",
            cfa=False,
            debayer=False,
            equalize_cfa=False,
            fix_xtrans=False,
            dark_optimization=DARK_OPTIMIZATIONS[0],
            astrophoto_result_scope="",
        ):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            if bias and bias_level:
                raise StorageError("INVALID_SIRIL_ARGUMENTS", "Choose a bias frame or expression")
            if correction not in CORRECTIONS or dark_optimization not in DARK_OPTIMIZATIONS:
                raise StorageError("INVALID_SIRIL_ARGUMENTS")
            if correction == "Dark" and not dark or correction == "Bad pixel map" and not bad_pixel_map:
                raise StorageError("INVALID_SIRIL_ARGUMENTS", "Connect the selected correction input")
            if correction == "Dark" and bool(cold_sigma) != bool(hot_sigma):
                raise StorageError("INVALID_SIRIL_ARGUMENTS", "Provide both thresholds or leave both empty")
            if correction == "Dark" and cold_sigma:
                try:
                    if not all(math.isfinite(float(v)) for v in (cold_sigma, hot_sigma)):
                        raise ValueError()
                except (ValueError, TypeError) as exc:
                    raise StorageError("INVALID_SIRIL_PARAMETERS") from exc
            if dark_optimization != "Off" and (not dark or not (bias or bias_level)):
                raise StorageError("INVALID_SIRIL_ARGUMENTS", "Dark optimization requires bias and dark")
            owner = cls.result_scope(astrophoto_result_scope, "calibration")
            storage = cls.storage()
            options = {
                "correction": correction,
                "bad_pixel_map": bad_pixel_map,
                "cold_sigma": cold_sigma,
                "hot_sigma": hot_sigma,
                "cfa": cfa,
                "debayer": debayer,
                "equalize_cfa": equalize_cfa,
                "fix_xtrans": fix_xtrans,
                "dark_optimization": dark_optimization,
            }
            with storage.formal_processing:
                result = calibrate_images(
                    storage,
                    cls.runtime.processing_bundle.software,
                    image_path or folder_path,
                    owner,
                    bool(folder_path),
                    throw_exception_if_processing_interrupted,
                    calibration={"bias": bias, "dark": dark, "flat": flat},
                    bias_level=bias_level,
                    calibration_options=options,
                )
            if folder_path:
                path, report = result
                return cls.path_output(None, path, ui={"astrophoto_batch": [report]})
            return cls.path_output(result, None)

    return SirilCalibrationNode


DEFINITION = NodeDefinition(
    "calibrate",
    "AstroPhotoSirilCalibration",
    {
        "display_name": "图像校准",
        "description": "使用偏置场、暗场和平场校准单张或批量图像。",
        "inputs": {
            "image_path": {"name": "待校准 · 文件路径", "tooltip": "连接一张待校准图像。\n\n文件和文件夹输入必须二选一。"},
            "folder_path": {"name": "待校准 · 文件夹路径", "tooltip": "连接包含待校准图像的文件夹。\n\n文件和文件夹输入必须二选一。"},
            "bias": {"name": "偏置场 · 文件路径", "tooltip": "连接匹配的偏置主帧，用于扣除偏置信号。\n\n暗场优化需要偏置主帧或偏置常量／表达式，两者不能同时使用。"},
            "dark": {"name": "暗场 · 文件路径", "tooltip": "连接匹配的暗场主帧，用于扣除暗电流等信号。\n\n使用暗场检测坏像素或启用暗场优化时必须连接。"},
            "flat": {"name": "平场 · 文件路径", "tooltip": "连接匹配的平场主帧，用于校正暗角和灰尘阴影。\n\n启用均衡 CFA 平场通道时必须连接。"},
            "bad_pixel_map": {"name": "坏像素图 · 文件路径", "tooltip": "连接标识需要修复位置的坏像素图。\n\n坏像素修复方式选择坏像素图时必须连接。"},
            "bias_level": {"name": "偏置常量或表达式", "tooltip": "在已知均匀偏置且不使用偏置主帧时，填写偏置常量或表达式。\n\n可填写 256 或 64*$OFFSET；不能同时连接偏置主帧。"},
            "correction": {"name": "坏像素修复方式", "tooltip": "选择坏像素修复方式。\n\n关闭：不修复坏像素。\n暗场：从连接的暗场主帧检测坏像素，可设置阈值。\n坏像素图：修复连接的坏像素图中指定的位置。\n\n选择暗场或坏像素图时，需要连接对应输入。"},
            "cold_sigma": {"name": "暗坏像素阈值 (σ)", "tooltip": "控制暗坏像素检测灵敏度，单位为 σ。\n\n仍有暗点时可尝试降低；正常细节被误修时可尝试提高。数值越小通常检测更多暗点，但更容易误修；越大越保守，也可能遗漏坏像素。\n\n仅坏像素修复方式为暗场时可用。0 关闭暗坏像素修复；两个阈值须同时填写或同时留空以使用 Siril 默认值。"},
            "hot_sigma": {"name": "亮坏像素阈值 (σ)", "tooltip": "控制亮坏像素检测灵敏度，单位为 σ。\n\n仍有亮点时可尝试降低；星点或亮部细节被误修时可尝试提高。数值越小通常检测更多亮点，但更容易误修；越大越保守，也可能遗漏坏像素。\n\n仅坏像素修复方式为暗场时可用。0 关闭亮坏像素修复；两个阈值须同时填写或同时留空，留空时 Siril 默认亮阈值为 3。"},
            "cfa": {"name": "CFA 坏像素修复", "tooltip": "控制坏像素修复是否考虑 CFA 排列。\n\n开启：用于尚未去马赛克的 CFA 图像。\n关闭：采用普通修复。\n\n坏像素修复方式为关闭时不可用。"},
            "debayer": {"name": "去马赛克", "tooltip": "控制是否在校准后对 CFA 图像去马赛克。\n\n开启：校准后直接生成彩色图像。\n关闭：保留未去马赛克数据，用于后续 CFA Drizzle。"},
            "equalize_cfa": {"name": "均衡 CFA 平场通道", "tooltip": "控制是否均衡 CFA 平场主帧各通道的平均强度。\n\n开启：减少平场通道差异引入的色偏。\n关闭：使用未经均衡的平场。\n\n需要连接匹配的平场主帧。"},
            "fix_xtrans": {"name": "修正 X-Trans 伪影", "tooltip": "控制是否修正 X-Trans 暗场和偏置场中的自动对焦像素图案。\n\n开启：用于受此图案影响的富士 X-Trans 数据。\n关闭：不执行此修正。"},
            "dark_optimization": {"name": "暗场优化", "tooltip": "选择扣除前如何缩放暗场主帧。\n\n关闭：不缩放暗场。\n自动：估计缩放系数。\n按曝光时间：根据曝光时间计算系数。\n\n选择自动或按曝光时间时，需要暗场主帧及偏置主帧或偏置常量。"},
        },
        "outputs": {"0": {"name": "校准结果 · 文件路径", "tooltip": "校准后图像的文件路径；输入文件时可用。"}, "1": {"name": "校准结果 · 文件夹路径", "tooltip": "包含校准后图像的文件夹路径；输入文件夹时可用。"}},
    },
    load_node,
    {
        "id": "calibration",
        "title": "Calibrate Images",
        "title_zh": "图像校准",
        "description": "Calibrates images using bias, dark and flat given in argument.",
        "description_zh": "使用偏置场、暗场和平场校准单张或批量图像。",
        "usage": "",
        "requires": [],
        "search_aliases": ["calibrate", "calibrate_single", "图像校准", "校准图像", "批量校准图像"],
    },
)
