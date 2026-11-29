"""Spectrophotometric calibration using explicit Siril spectral references."""

import math
import re
from pathlib import Path
from sys import float_info

from ._dependencies import errors, fits as frame_io, paths
from .node_definition import NodeDefinition
from .processing import prepare_result, publish_frame, run_script, script_target
from .session import quote
from .software import SirilTemporaryDirectory

LISTS = {
    "oscsensor": "OSC Sensors", "monosensor": "Mono Sensors",
    "redfilter": "Red Filters", "greenfilter": "Green Filters", "bluefilter": "Blue Filters",
    "oscfilter": "OSC Filters", "osclpf": "OSC Low-Pass Filters", "whiteref": "White References",
}
SUCCESS = "Spectrophotometric Color Calibration succeeded."
LOCAL_FALLBACK = "Local Gaia catalog is unavailable, reverting to online Gaia catalog via ESA"


def parse_references(log):
    """Parse separate, ordered list command sections from the C-locale CLI log."""
    sections = re.split(r"(?m)^log: Running command: spcc_list\s*$", log)
    if len(sections) != len(LISTS) + 1:
        raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not return the requested SPCC lists.")
    result = {}
    for (key, heading), section in zip(LISTS.items(), sections[1:]):
        lines = section.splitlines()
        try:
            start = lines.index(f"log: {heading}") + 1
        except ValueError as exc:
            raise errors.StorageError("SIRIL_RUN_FAILED", f"Missing SPCC list: {heading}.") from exc
        values = []
        for line in lines[start:]:
            if not line.startswith("log: ") or line.startswith(("log: Setting CWD", "log: Script execution")):
                break
            values.append(line[5:])
        result[key] = values
    return result


def _references(cli, directory, checkpoint):
    commands = tuple(f"spcc_list {key}" for key in LISTS)
    return parse_references(run_script(cli, directory, directory, commands, checkpoint, timeout=120))


def list_spcc_references(runtime, software, interrupted):
    cli, checkpoint = script_target(runtime, software, interrupted)
    with SirilTemporaryDirectory(dir=runtime.root / "runtime", prefix="spcc-list-") as directory:
        return _references(cli, Path(directory), checkpoint)


def _argument(name, value, entries):
    if not isinstance(value, str) or not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", f"Choose a valid SPCC {name}.")
    if value not in entries:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", f"SPCC {name} is not in the installed spectral database.")
    return quote(f"-{name}={value}")


def spcc_arguments(values, references):
    mode = values["sensor_type"]
    if mode not in ("mono", "osc") or values["catalog"] not in ("remote", "local"):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    required = (("monosensor", "monosensor"), ("rfilter", "redfilter"), ("gfilter", "greenfilter"), ("bfilter", "bluefilter")) if mode == "mono" else (("oscsensor", "oscsensor"), ("oscfilter", "oscfilter"), ("osclpf", "osclpf"))
    args = [_argument(name, values[name], references[key]) for name, key in required]
    args.append(_argument("whiteref", values["whiteref"], references["whiteref"]))
    args.append("-catalog=gaia" if values["catalog"] == "remote" else "-catalog=localgaia")
    mag_mode = values["mag_mode"]
    if mag_mode not in ("auto", "offset", "absolute"):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    numbers = ("low", "high") + (("magnitude",) if mag_mode != "auto" else ())
    if values["narrowband"]:
        numbers += ("rwl", "gwl", "bwl", "rbw", "gbw", "bbw")
    if any(type(values[n]) not in (int, float) or not math.isfinite(values[n]) for n in numbers):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    if not 0.1 <= values["low"] <= 10 or not 0.1 <= values["high"] <= 10:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    if mag_mode == "absolute" and values["magnitude"] < 0:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    if mag_mode != "auto":
        args.append(f"-limitmag={values['magnitude']:+.17g}" if mag_mode == "offset" else f"-limitmag={values['magnitude']:.17g}")
    args.append(f"-bgtol={values['low']:.17g},{values['high']:.17g}")
    if type(values["narrowband"]) is not bool:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    if values["narrowband"]:
        if any(not 380 <= values[n] <= 700 for n in ("rwl", "gwl", "bwl")) or any(not 1 <= values[n] <= 40 for n in ("rbw", "gbw", "bbw")):
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
        args.append("-narrowband")
        args.extend(f"-{n}={values[n]:.17g}" for n in ("rwl", "gwl", "bwl", "rbw", "gbw", "bbw"))
    return "spcc " + " ".join(args)


def calibrate(runtime, software, image_path, scope_id, interrupted, values, catalog_folder=""):
    _, source = frame_io.resolve_input(runtime, image_path)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        # Keep discovery and processing in separate directories because each script has its own initfile.
        listing = work / "spectral-lists"
        listing.mkdir()
        refs = _references(cli, listing, checkpoint)
        command = spcc_arguments(values, refs)
        if values["catalog"] == "local":
            if not catalog_folder:
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Connect the local Gaia XP catalog folder.")
            catalog_path = paths.canonicalize_root(catalog_folder)
            if not catalog_path.is_dir():
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "The Gaia XP catalog folder does not exist.")
        else:
            # Siril's local-catalog test constructs std::string from this setting even in remote mode.
            catalog_path = work
        catalog_setting = f"core.catalogue_gaia_photo={catalog_path.as_posix()}"
        if any(ord(c) < 32 or ord(c) == 127 for c in catalog_setting):
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
        commands = ("online" if values["catalog"] == "remote" else "offline", "spcc_list whiteref", f"set photometry.is_mono={'true' if values['sensor_type'] == 'mono' else 'false'}",
                    f"set {quote(catalog_setting)}", f"load {quote(source.as_posix())}", command, "save result")
        log = run_script(cli, work, work, commands, checkpoint, timeout=3600)
        if LOCAL_FALLBACK in log or f"log: {SUCCESS}" not in log:
            raise errors.StorageError("SIRIL_RUN_FAILED", "SPCC did not complete using the selected catalog. " + log[-2500:])
        return publish_frame(scope, work, work / "result.fit", checkpoint)


DEFAULTS = {"sensor_type": "mono", "catalog": "remote", "mag_mode": "auto", "magnitude": 0.0,
            "low": 2.8, "high": 2.0, "narrowband": False,
            "rwl": 656.28, "gwl": 500.7, "bwl": 486.1, "rbw": 10.0, "gbw": 10.0, "bbw": 10.0,
            "monosensor": "", "rfilter": "", "gfilter": "", "bfilter": "",
            "oscsensor": "", "oscfilter": "", "osclpf": "", "whiteref": "Average Spiral Galaxy"}


def load_node():
    from comfy_api.latest import io
    from .commands import COMMANDS
    from .node import FolderPath, ImagePath, SirilNode

    class SirilSPCCNode(SirilNode):
        @classmethod
        def define_schema(cls):
            inputs = [ImagePath.Input("image_path", display_name="To calibrate · File path", tooltip="Connect a plate-solved RGB FITS image with valid WCS."),
                      FolderPath.Input("catalog_folder", display_name="Gaia XP catalog · Folder path", optional=True, tooltip="Connect the local Gaia DR3 XP sampled catalog folder when using the local catalog."),
                      io.Combo.Input("sensor_type", options=["mono", "osc"], default="mono", display_name="Sensor type", tooltip="Choose the sensor used for the image.\n\nMono: select the monochrome sensor and R, G and B filters.\nOSC: select the color sensor, filter and low-pass filter."),
                      io.Combo.Input("catalog", options=["remote", "local"], default="remote", display_name="Gaia XP catalog", tooltip="Choose the Gaia DR3 XP sampled star catalog.\n\nRemote: query the online catalog.\nLocal: use the connected catalog folder; the node rejects a remote fallback.")]
            labels = {"monosensor": "Mono sensor", "rfilter": "Red filter", "gfilter": "Green filter", "bfilter": "Blue filter", "oscsensor": "OSC sensor", "oscfilter": "OSC filter", "osclpf": "OSC low-pass filter", "whiteref": "White reference"}
            for key, label in labels.items():
                inputs.append(io.String.Input(key, default=DEFAULTS[key], display_name=label, tooltip="Enter the exact name from the installed Siril SPCC spectral database. The node validates the name against that database."))
            inputs.extend([
                io.Combo.Input("mag_mode", options=["auto", "offset", "absolute"], default="auto", display_name="Magnitude limit mode", tooltip="Choose how to determine the limiting magnitude.\n\nAuto: use the field of view.\nOffset: adjust the calculated limit.\nAbsolute: use the specified value."),
                io.Float.Input("magnitude", default=0.0, min=-float_info.max, max=float_info.max, display_name="Magnitude limit", tooltip="Set the magnitude offset or absolute limit. Higher values can include fainter stars but increase query time. Ignored in Auto mode."),
                io.Float.Input("low", default=2.8, min=0.1, max=10.0, display_name="Background low tolerance (σ)", tooltip="Control rejection of low background outliers. Reduce it to reject more low values; increase it to retain more samples, including possible outliers."),
                io.Float.Input("high", default=2.0, min=0.1, max=10.0, display_name="Background high tolerance (σ)", tooltip="Control rejection of high background outliers. Reduce it to reject more high values; increase it to retain more samples, including possible outliers."),
                io.Boolean.Input("narrowband", default=False, display_name="Narrowband", tooltip="Choose whether to use synthetic narrowband filters.\n\nOn: use the specified wavelengths and bandwidths.\nOff: use the chosen filter responses.")])
            for key, label in (("rwl", "Red wavelength (nm)"), ("gwl", "Green wavelength (nm)"), ("bwl", "Blue wavelength (nm)"), ("rbw", "Red bandwidth (nm)"), ("gbw", "Green bandwidth (nm)"), ("bbw", "Blue bandwidth (nm)")):
                wavelength = key.endswith("wl")
                inputs.append(io.Float.Input(key, default=DEFAULTS[key], min=380.0 if wavelength else 1.0, max=700.0 if wavelength else 40.0, display_name=label, tooltip="Set the filter center wavelength in nanometers." if wavelength else "Set the filter bandwidth in nanometers. Available in narrowband mode."))
            inputs.append(cls.scope_input())
            return io.Schema(node_id=DEFINITION.node_id, display_name="Spectrophotometric Color Calibration", category=COMMANDS["spcc"].category, description="Calibrate a plate-solved RGB image with stellar spectra and measured sensor responses.", search_aliases=DEFINITION.catalogue_overrides["search_aliases"], inputs=inputs, outputs=[ImagePath.Output(id="image_result", display_name="Calibrated · File path", tooltip="Path of the spectrophotometrically calibrated FITS image.")], hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path, catalog_folder="", astrophoto_result_scope="", **kwargs):
            from comfy.model_management import throw_exception_if_processing_interrupted
            storage = cls.storage()
            values = {**DEFAULTS, **kwargs}
            with storage.formal_processing:
                result = calibrate(storage, cls.runtime.processing_bundle.software, image_path, cls.result_scope(astrophoto_result_scope, "spcc"), throw_exception_if_processing_interrupted, values, catalog_folder)
            return cls.path_output(result)

    return SirilSPCCNode


_ZH_LABELS = {"monosensor": "单色传感器", "rfilter": "红色滤镜", "gfilter": "绿色滤镜", "bfilter": "蓝色滤镜", "oscsensor": "彩色传感器", "oscfilter": "彩色相机滤镜", "osclpf": "彩色相机低通滤镜", "whiteref": "白参考"}
_ZH_INPUTS = {key: {"name": label, "tooltip": "填写已安装的 Siril SPCC 光谱数据库中的准确名称。节点会检查名称是否存在。"} for key, label in _ZH_LABELS.items()}
_ZH_INPUTS.update({
    "image_path": {"name": "待校准 · 文件路径", "tooltip": "连接已完成星空解析、具有有效 WCS 的 RGB FITS 图像。"},
    "catalog_folder": {"name": "Gaia XP 星表 · 文件夹路径", "tooltip": "选择本地星表时，连接 Gaia DR3 XP sampled 星表文件夹。"},
    "sensor_type": {"name": "传感器类型", "tooltip": "选择拍摄图像时使用的传感器。\n\n单色：选择单色传感器及红、绿、蓝滤镜。\n彩色：选择彩色传感器、滤镜和低通滤镜。"},
    "catalog": {"name": "Gaia XP 星表", "tooltip": "选择 Gaia DR3 XP sampled 星表。\n\n远程：联网查询星表。\n本地：使用连接的星表文件夹；节点会拒绝静默回退到远程星表。"},
    "mag_mode": {"name": "极限星等模式", "tooltip": "选择极限星等的计算方式。\n\n自动：根据视场计算。\n相对调整：在计算值上调整。\n指定值：使用指定星等。"},
    "magnitude": {"name": "极限星等", "tooltip": "设置极限星等的偏移量或指定值。\n\n较大的值可能包含更暗的恒星，但查询时间可能增加。自动模式下忽略此值。"},
    "low": {"name": "背景低值容差 (σ)", "tooltip": "控制低背景异常值的排除范围。\n\n需要排除更多低值时可减小；有效样本被排除过多时可增大。较大的值可能保留更多异常值。"},
    "high": {"name": "背景高值容差 (σ)", "tooltip": "控制高背景异常值的排除范围。\n\n需要排除更多高值时可减小；有效样本被排除过多时可增大。较大的值可能保留更多异常值。"},
    "narrowband": {"name": "窄带模式", "tooltip": "控制是否使用合成窄带滤镜。\n\n开启：使用指定的波长和带宽。\n关闭：使用所选滤镜响应。"},
})
for _key, _label in (("rwl", "红色波长 (nm)"), ("gwl", "绿色波长 (nm)"), ("bwl", "蓝色波长 (nm)"), ("rbw", "红色带宽 (nm)"), ("gbw", "绿色带宽 (nm)"), ("bbw", "蓝色带宽 (nm)")):
    _ZH_INPUTS[_key] = {"name": _label, "tooltip": "设置滤镜的中心波长。仅在窄带模式下使用。" if _key.endswith("wl") else "设置滤镜带宽。仅在窄带模式下使用。"}

DEFINITION = NodeDefinition("spcc", "AstroPhotoSiril_spcc", {"display_name": "光谱测光色彩校准", "description": "利用恒星光谱及传感器响应校准已解析的 RGB 图像。", "inputs": _ZH_INPUTS, "outputs": {"0": {"name": "校准结果 · 文件路径", "tooltip": "光谱测光校准后的 FITS 图像路径。"}}}, load_node, {"id": "spcc", "title": "Spectrophotometric Color Calibration", "title_zh": "光谱测光色彩校准", "description": "Calibrate a plate-solved RGB image with stellar spectra and measured sensor responses.", "description_zh": "利用恒星光谱及传感器响应校准已解析的 RGB 图像。", "search_aliases": ["spcc", "光谱测光色彩校准"]})
