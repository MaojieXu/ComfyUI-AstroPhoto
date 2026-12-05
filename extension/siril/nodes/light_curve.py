"""Differential light curves from timestamped, registered image frames."""

import csv
import math
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from sys import float_info

from .._dependencies import errors, fits
from .cropping import crop_frames
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote
from ..cli import SirilTemporaryDirectory


@dataclass(frozen=True)
class PhotometryOptions:
    channel: str = "red"
    target_x: int = 0
    target_y: int = 0
    references: str = ""
    annulus: str = "manual"
    inner: float = 20.
    outer: float = 30.
    aperture_mode: str = "dynamic"
    aperture: float = 10.
    dynamic_ratio: float = 4.
    gain: float = 2.3
    minimum: int = 0
    maximum: int = 60000
    star_source: str = "manual"
    target_name: str = ""
    catalog: str = "apass"
    field: str = "wide"
    delta_mag: float = 3.
    delta_color: float = .5
    magnitude_error: float = .03


def _positive(value, minimum):
    return type(value) in (float, int) and math.isfinite(value) and value >= minimum


def parse_references(text):
    if not isinstance(text, str):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Reference coordinates must be text")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    refs = []
    for line in lines:
        match = re.fullmatch(r"(\d+)\s*,\s*(\d+)", line)
        if not match:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Enter one reference X,Y pair per line")
        refs.append(tuple(map(int, match.groups())))
    if not refs or len(refs) > 19:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Provide between 1 and 19 reference stars")
    return refs


def commands(options):
    if options.star_source not in ("manual", "online"):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid comparison-star source")
    refs = parse_references(options.references) if options.star_source == "manual" else []
    if refs and (len(set(refs)) != len(refs) or (options.target_x, options.target_y) in refs):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Target and comparison star coordinates must be distinct")
    if (options.channel not in ("red", "green", "blue") or options.annulus not in ("manual", "automatic")
            or options.aperture_mode not in ("dynamic", "fixed")
            or (options.star_source == "manual" and (type(options.target_x) is not int or type(options.target_y) is not int
                or min(options.target_x, options.target_y) < 0))
            or (options.annulus == "manual" and (not _positive(options.inner, 1) or not _positive(options.outer, 2) or options.inner >= options.outer))
            or (options.aperture_mode == "fixed" and not _positive(options.aperture, 1)) or not _positive(options.gain, 5e-324)
            or type(options.minimum) is not int or type(options.maximum) is not int
            or not -65536 <= options.minimum < options.maximum <= 65535 or options.maximum <= 0
            or (options.aperture_mode == "dynamic" and (not _positive(options.dynamic_ratio, 1) or options.dynamic_ratio > 5))):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid photometry settings")
    dyn = options.dynamic_ratio if options.aperture_mode == "dynamic" else 0
    inner, outer = (options.inner, options.outer) if options.annulus == "manual" else (20., 30.)
    aperture = options.aperture if options.aperture_mode == "fixed" else 10.
    settings = (f"setphot -inner={inner:.17g} -outer={outer:.17g} -aperture={aperture:.17g} "
                f"-dyn_ratio={dyn:.17g} -gain={options.gain:.17g} -min_val={options.minimum} -max_val={options.maximum}")
    args = ["light_curve src", str(("red", "green", "blue").index(options.channel))]
    if options.annulus == "automatic":
        args.append("-autoring")
    if options.star_source == "manual":
        args.append(f"-at={options.target_x},{options.target_y}")
        args.extend(f"-refat={x},{y}" for x, y in refs)
    else:
        comparison_command(options)  # Validate before any work or network request.
        args.append("-ninastars=stars.csv")
    return settings, " ".join(args)


def comparison_command(options):
    name = options.target_name
    values = (options.delta_mag, options.delta_color)
    if (not isinstance(name, str) or not name.strip() or any(ord(c) < 32 or ord(c) == 127 for c in name)
            or options.catalog not in ("apass", "nomad") or options.field not in ("wide", "narrow")
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in values)
            or not 0 <= options.delta_mag <= 6 or not 0 <= options.delta_color <= .7
            or (options.catalog == "apass" and (type(options.magnitude_error) not in (int, float)
                or not math.isfinite(options.magnitude_error) or not 0 <= options.magnitude_error <= .1))):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid online comparison-star settings")
    args = ["findcompstars", quote(name.strip()), f"-catalog={options.catalog}",
            f"-dvmag={options.delta_mag:.17g}", f"-dbv={options.delta_color:.17g}"]
    if options.field == "narrow":
        args.append("-narrow")
    if options.catalog == "apass":
        args.append(f"-emag={options.magnitude_error:.17g}")
    args.append("-out=stars.csv")
    return " ".join(args)


def validate_star_list(path):
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(line for line in stream if not line.startswith("#"))
            if not reader.fieldnames or not {"ra", "dec", "name", "type"} <= {s.strip().lower() for s in reader.fieldnames}:
                raise ValueError("Missing star list columns")
            targets = references = 0
            for row in reader:
                entry = {k.strip().lower(): v for k, v in row.items() if k is not None}
                kind = (entry.get("type") or "").strip().lower()
                if kind not in {"target", "comp1", "comp2"}:
                    continue
                ra, dec = float(entry["ra"]), float(entry["dec"])
                if not (math.isfinite(ra) and 0 <= ra < 360 and math.isfinite(dec) and -90 <= dec <= 90 and (entry.get("name") or "").strip()):
                    raise ValueError("Invalid star coordinates or name")
                targets += kind == "target"
                references += kind in {"comp1", "comp2"}
            if targets != 1 or not references:
                raise ValueError("Star list requires one target and at least one comparison star")
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, csv.Error) as exc:
        raise errors.StorageError("SIRIL_RUN_FAILED", "Invalid or incomplete comparison-star list") from exc


def frame_information(frames, channel, checkpoint):
    from astropy.io import fits as astrofits
    from astropy.time import Time, TimeDelta

    keys = set()
    exposure = None
    geometry = None
    for frame in frames:
        checkpoint()
        info, _ = fits.inspect_fits(frame)
        if info.channels <= ("red", "green", "blue").index(channel):
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Selected channel is unavailable")
        current = (info.width, info.height, info.channels)
        if geometry is not None and geometry != current:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "All frames must share dimensions and channels")
        geometry = current
        try:
            with astrofits.open(frame, mode="readonly", memmap=False) as hdus:
                _, hdu = fits.image_hdu(hdus)
                date = hdu.header["DATE-OBS"]
                seconds = float(hdu.header["EXPTIME"])
                moment = Time(str(date), format="isot", scale="utc")
                if not math.isfinite(seconds) or seconds <= 0:
                    raise ValueError("Invalid exposure")
                jd = float((moment + TimeDelta(seconds / 2, format="sec")).jd)
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Every frame requires DATE-OBS and a positive EXPTIME") from exc
        if exposure is not None and seconds != exposure:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "All frames must have equal exposure")
        exposure = seconds
        key = f"{jd:.6f}"
        if key in keys:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Observation times collide at Siril's six-decimal JD precision")
        keys.add(key)
    return keys, geometry


def require_reference_wcs(frame):
    from astropy.io import fits as astrofits
    from astropy.wcs import WCS

    try:
        with astrofits.open(frame, mode="readonly", memmap=False) as hdus:
            _, hdu = fits.image_hdu(hdus)
            header = hdu.header
            wcs = WCS(header)
            # Siril 1.4.5 requires an explicit CD or PC transform in addition to celestial axes.
            if not wcs.has_celestial or not any(key.startswith(("CD1_", "PC1_")) for key in header):
                raise ValueError("Missing celestial WCS transform")
            matrix = wcs.celestial.pixel_scale_matrix
            if (not all(math.isfinite(float(v)) for v in matrix.flat)
                    or not all(math.isfinite(float(v)) for v in wcs.celestial.wcs.crval)
                    or float(matrix[0, 0] * matrix[1, 1] - matrix[0, 1] * matrix[1, 0]) == 0):
                raise ValueError("Invalid celestial WCS transform")
    except (OSError, ValueError, TypeError) as exc:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "The reference frame needs a valid celestial WCS") from exc


def parse_curve(text, expected):
    headers = []
    seen = set()
    retained = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            headers.append(raw)
            continue
        columns = line.split()
        if len(columns) != 3 or not re.fullmatch(r"\d+\.\d{6}", columns[0]):
            raise errors.StorageError("SIRIL_RUN_FAILED", "Invalid light curve row")
        key = columns[0]
        if key not in expected or key in seen:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot map light curve timestamp to one input frame")
        seen.add(key)
        try:
            magnitude, uncertainty = map(float, columns[1:])
        except ValueError as exc:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Invalid light curve values") from exc
        if math.isfinite(magnitude) and math.isfinite(uncertainty) and uncertainty >= 0:
            retained.append(raw)
    if not any(re.fullmatch(r"#\s*JD_UT\s+V-C\s+err\s*", line) for line in headers):
        raise errors.StorageError("SIRIL_RUN_FAILED", "Missing light curve data header")
    if not retained:
        raise errors.StorageError("SIRIL_RUN_FAILED", "No valid light curve points")
    return "\n".join((*headers, *retained)) + "\n", len(expected) - len(retained)


def measure_light_curve(runtime, software, folder, scope_id, options, interrupted):
    from ..batch import convert_frames

    def run_managed(*args, **kwargs):
        return run_script(*args, manage_process_tree=True, **kwargs)

    settings, operation = commands(options)
    frames = crop_frames(folder)  # Rejects Drizzle weight folders.
    source = frames[0].parent
    for seq in source.glob("*.seq"):
        header = next((line for line in seq.read_text(encoding="utf-8").splitlines() if line.startswith("S ")), "")
        if header and header.split()[-1] == "1":
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Drizzle sequences are not supported for photometry")
    cli, checkpoint = script_target(runtime, software, interrupted)
    expected, geometry = frame_information(frames, options.channel, checkpoint)
    if options.star_source == "online":
        require_reference_wcs(frames[0])
    # Siril selects a square with sides 3 * outer; auto annulus is validated by Siril.
    if options.star_source == "manual" and options.annulus == "manual":
        radius = 1.5 * options.outer
        for x, y in [(options.target_x, options.target_y), *parse_references(options.references)]:
            if x - radius < 0 or y - radius < 0 or x + radius >= geometry[0] or y + radius >= geometry[1]:
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Star aperture is outside the image")
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        target = scope.output(work, "folder_result")
        target.mkdir(parents=True)
        # Drain CLI descendants and clean their working directory before publishing.
        with SirilTemporaryDirectory(prefix="photometry-", dir=work) as scratch:
            scratch = Path(scratch)
            staged = scratch / "input"
            staged.mkdir()
            orientations = []
            for index, frame in enumerate(frames):
                checkpoint()
                info, _ = fits.inspect_fits(frame)
                name = f"frame_{index:06d}.fit"
                shutil.copyfile(frame, staged / name)
                if dict(info.metadata).get("ROWORDER", "").strip().upper() == "TOP-DOWN":
                    orientations.append(f"mirrorx_single {name}")
            scripts = scratch / "scripts"
            scripts.mkdir()
            if orientations:
                run_managed(cli, staged, scripts, orientations, checkpoint, timeout=3600)
                (scripts / "command.ssf").unlink()
                (scripts / "siril.config").unlink()
            sequence = scratch / "sequence"
            sequence.mkdir()
            converted, rejected = convert_frames(cli, staged, scripts, sequence, checkpoint, runner=run_managed)
            if rejected or len(converted) != len(frames):
                raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot map converted frames to all observations")
            measure_scripts = scratch / "measurement"
            measure_scripts.mkdir()
            if options.star_source == "online":
                operations = ("getref src", "setref src 1", f"load {quote(converted[0].name)}", "online",
                              comparison_command(options), "offline", settings, operation)
            else:
                operations = (settings, operation)
            try:
                log = run_managed(cli, sequence, measure_scripts, operations, checkpoint, timeout=3600)
            except errors.StorageError as exc:
                if options.star_source == "online" and exc.code == "SIRIL_RUN_FAILED":
                    raise errors.StorageError("SIRIL_RUN_FAILED", "Online comparison-star lookup or photometry failed; check network, target name, WCS and star catalog") from exc
                raise
            data = sequence / "light_curve.dat"
            if not data.is_file():
                raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not produce a light curve")
            clean, failed = parse_curve(data.read_text(encoding="utf-8"), expected)
            if options.star_source == "online":
                stars = sequence / "stars.csv"
                validate_star_list(stars)
                shutil.copyfile(stars, target / "stars.csv")
            (target / "light_curve.dat").write_text(clean, encoding="utf-8")
            # A plot containing invalid points would not represent the published data.
            plot = sequence / "light_curve.png"
            if not failed and plot.is_file():
                shutil.copyfile(plot, target / plot.name)
        checkpoint()
        scope.publish(work, folders=(target,))
        report = {"total": len(frames), "failed": failed}
        if "Only one reference star was validated" in log:
            report["single_reference"] = True
        return scope.output(scope.root, "folder_result"), report


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, SirilNode

    class LightCurveNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Differential Light Curve", category=COMMANDS["light_curve"].category,
                description="Measure a target against comparison stars in timestamped, aligned FITS frames. Results are approximate differential magnitudes.",
                search_aliases=DEFINITION.catalogue_overrides["search_aliases"],
                inputs=[FolderPath.Input("folder_path", display_name="Observations · Folder path", tooltip="Connect aligned FITS frames with UTC DATE-OBS and matching positive EXPTIME. Drizzle sequences are not supported."),
                    io.Combo.Input("star_source", options=["manual", "online"], default="manual", display_name="Comparison-star source", tooltip="Choose how comparison stars are selected.\n\nManual: enter pixel coordinates.\nOnline: query SIMBAD and the selected star catalog using the target name and reference-frame sky field. Requires network access and a valid celestial WCS."),
                    io.Combo.Input("channel", options=["red", "green", "blue"], default="red", display_name="Measurement channel", tooltip="Choose the image channel used for photometry.\n\nRed: use the first channel, including monochrome images.\nGreen / Blue: use the matching RGB channel."),
                    io.Int.Input("target_x", default=0, min=0, max=2147483647, display_name="Target X (px)", tooltip="Set the horizontal location of the variable star in the reference image, from the upper-left corner. The measurement aperture must fit inside the image. Only used for Manual comparison stars."),
                    io.Int.Input("target_y", default=0, min=0, max=2147483647, display_name="Target Y (px)", tooltip="Set the vertical location of the variable star in the reference image, downward from the upper-left corner. The measurement aperture must fit inside the image. Only used for Manual comparison stars."),
                    io.String.Input("references", default="", multiline=True, display_name="Comparison stars (X,Y)", tooltip="Enter one comparison star's integer X,Y coordinates per line, using the same reference image as the target. Supply 1–19 stars; multiple reliable references improve calibration. Only used for Manual comparison stars."),
                    io.String.Input("target_name", default="", display_name="Target star name", tooltip="Enter the target's catalog name for the online SIMBAD lookup. The name and sky field are sent to remote services.\n\nOnly used for Online comparison stars; the reference frame needs celestial WCS."),
                    io.Combo.Input("catalog", options=["apass", "nomad"], default="apass", display_name="Comparison catalog", tooltip="Choose the online comparison catalog.\n\nAPASS: includes magnitude uncertainty filtering.\nNOMAD: Siril does not apply the magnitude-error filter.\n\nOnly used for Online comparison stars."),
                    io.Combo.Input("field", options=["wide", "narrow"], default="wide", display_name="Search field", tooltip="Choose the comparison-star search field.\n\nWide: include the full field.\nNarrow: avoid the corners of the image.\n\nOnly used for Online comparison stars."),
                    io.Float.Input("delta_mag", default=3., min=0., max=6., step=.1, round=False, display_name="Magnitude difference", tooltip="Limit visual magnitude difference from the target.\n\nIncrease to accept stars with more different magnitudes; decrease to select closer matches, potentially leaving fewer candidates.\n\nOnly used for Online comparison stars; range 0–6."),
                    io.Float.Input("delta_color", default=.5, min=0., max=.7, step=.01, round=False, display_name="Color difference (B−V)", tooltip="Limit B−V color-index difference from the target.\n\nIncrease to allow a wider color range; decrease for closer color matches, potentially leaving fewer candidates.\n\nOnly used for Online comparison stars; range 0–0.7."),
                    io.Float.Input("magnitude_error", default=.03, min=0., max=.1, step=.01, round=False, display_name="Maximum magnitude error", tooltip="Limit the catalog's visual magnitude error.\n\nIncrease to allow less precise candidates; decrease to select more precise measurements, potentially leaving fewer stars.\n\nOnly used for Online comparison stars with APASS; NOMAD ignores it."),
                    io.Combo.Input("annulus", options=["manual", "automatic"], default="manual", display_name="Background annulus", tooltip="Choose how to set the background annulus.\n\nManual: enter inner and outer radii.\nAutomatic: estimate radii from reference-image star FWHM; Siril must detect stars."),
                    io.Float.Input("inner", default=20., min=1., max=float_info.max, step=1., round=False, display_name="Inner radius (px)", tooltip="Set the inner boundary of the background annulus. Increase to move it away from the star; decrease to sample nearer background. Larger rings may include neighboring stars.\n\nOnly used for a manual annulus and must be smaller than the outer radius."),
                    io.Float.Input("outer", default=30., min=2., max=float_info.max, step=1., round=False, display_name="Outer radius (px)", tooltip="Set the outer boundary of the background annulus. Increase for a larger background sample; decrease to reduce influence from distant structures. A larger value also requires more space near image edges.\n\nOnly used for a manual annulus and must exceed the inner radius."),
                    io.Combo.Input("aperture_mode", options=["dynamic", "fixed"], default="dynamic", display_name="Aperture mode", tooltip="Choose how the star aperture is set.\n\nDynamic: compute the radius from each star's FWHM and ratio.\nFixed: use the specified pixel radius."),
                    io.Float.Input("aperture", default=10., min=1., max=float_info.max, step=1., round=False, display_name="Fixed aperture (px)", tooltip="Set the fixed star aperture radius. Increase if star light is missed; decrease if excess background is included. A larger aperture can include more noise or nearby sources.\n\nOnly used in Fixed mode."),
                    io.Float.Input("dynamic_ratio", default=4., min=1., max=5., step=.1, round=False, display_name="Dynamic aperture ratio", tooltip="Set the aperture radius relative to half of the star FWHM. Increase to include more star light; decrease to limit background. Larger values can include more noise.\n\nOnly used in Dynamic mode; Siril accepts 1–5."),
                    io.Float.Input("gain", default=2.3, min=5e-324, max=float_info.max, step=.1, round=False, display_name="Fallback gain (e−/ADU)", tooltip="Set the camera conversion gain used when the FITS header has no gain. Use the camera's known gain; an incorrect value affects estimated measurement uncertainty. Must be positive."),
                    io.Int.Input("minimum", default=0, min=-65536, max=65534, display_name="Minimum pixel value", tooltip="Set the lower pixel validity threshold. Increase to reject more low-valued pixels; decrease to include more. Must be smaller than the maximum."),
                    io.Int.Input("maximum", default=60000, min=1, max=65535, display_name="Maximum pixel value", tooltip="Set the upper pixel validity threshold. Decrease to reject more near-saturated pixels; increase to allow brighter pixels. Must exceed the minimum and be no greater than 65535."), cls.scope_input()],
                outputs=[FolderPath.Output(id="folder_result", display_name="Light curve · Folder path", tooltip="Folder containing validated light_curve.dat and, when available, its PNG plot.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, folder_path, channel="red", target_x=0, target_y=0, references="", annulus="manual", inner=20., outer=30., aperture_mode="dynamic", aperture=10., dynamic_ratio=4., gain=2.3, minimum=0, maximum=60000, star_source="manual", target_name="", catalog="apass", field="wide", delta_mag=3., delta_color=.5, magnitude_error=.03, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted
            options = PhotometryOptions(channel=channel, target_x=target_x, target_y=target_y, references=references,
                annulus=annulus, inner=inner, outer=outer, aperture_mode=aperture_mode, aperture=aperture,
                dynamic_ratio=dynamic_ratio, gain=gain, minimum=minimum, maximum=maximum, star_source=star_source,
                target_name=target_name, catalog=catalog, field=field, delta_mag=delta_mag, delta_color=delta_color,
                magnitude_error=magnitude_error)
            storage = cls.storage()
            with storage.formal_processing:
                result, report = measure_light_curve(storage, cls.runtime.processing_bundle.software, folder_path,
                    cls.result_scope(astrophoto_result_scope, "light_curve"), options, throw_exception_if_processing_interrupted)
            return cls.path_output(result, ui={"astrophoto_batch": [report]})

    return LightCurveNode


DEFINITION = NodeDefinition("light_curve", "AstroPhotoSiril_light_curve", {
    "display_name": "差分光变曲线", "description": "对具备观测时间的已对齐 FITS 帧测量目标星与比较星，输出近似差分星等。",
    "inputs": {
        "folder_path": {"name": "观测序列 · 文件夹路径", "tooltip": "连接已对齐的 FITS 帧；每帧须包含 UTC DATE-OBS 和一致的正数 EXPTIME。暂不支持 Drizzle 序列。"},
        "star_source": {"name": "比较星来源", "tooltip": "选择如何确定比较星。\n\n手动：填写像素坐标。\n在线：使用目标名称和参考帧天空视场查询 SIMBAD 与所选星表。需要网络及有效天球 WCS。"},
        "channel": {"name": "测量通道", "tooltip": "选择测光使用的图像通道。\n\n红色：使用第一通道，单通道图像也选此项。\n绿色 / 蓝色：使用 RGB 中对应通道。"},
        "target_x": {"name": "目标星 X（像素）", "tooltip": "设置目标星在参考图中的水平位置，以图像左上角为原点。测量区域必须完全位于图像内；仅手动比较星模式使用。"},
        "target_y": {"name": "目标星 Y（像素）", "tooltip": "设置目标星在参考图中的垂直位置，从图像左上角向下计数。测量区域必须完全位于图像内；仅手动比较星模式使用。"},
        "references": {"name": "比较星坐标（X,Y）", "tooltip": "每行填写一颗比较星的整数 X,Y 坐标，与目标星使用同一参考图。填写 1–19 颗；多个可靠比较星有助于校准。仅手动比较星模式使用。"},
        "target_name": {"name": "目标星名称", "tooltip": "填写用于 SIMBAD 在线查询的目标星表名称。名称和天空视场会发送到远程服务。\n\n仅在线比较星模式可用；参考帧需要有效天球 WCS。"},
        "catalog": {"name": "比较星表", "tooltip": "选择在线比较星表。\n\nAPASS：可按星等误差筛选。\nNOMAD：Siril 不应用星等误差筛选。\n\n仅在线比较星模式可用。"},
        "field": {"name": "搜索视场", "tooltip": "选择比较星的搜索视场。\n\n宽：包含整个视场。\n窄：避开图像四角。\n\n仅在线比较星模式可用。"},
        "delta_mag": {"name": "星等差", "tooltip": "限制比较星和目标星的视觉星等差。\n\n提高可接受星等差异更大的星；降低可选择更接近的星，但候选数量可能减少。\n\n仅在线比较星模式可用，范围 0–6。"},
        "delta_color": {"name": "颜色差（B−V）", "tooltip": "限制比较星和目标星的 B−V 色指数差。\n\n提高可接受更宽的颜色范围；降低可选颜色更接近的星，但候选数量可能减少。\n\n仅在线比较星模式可用，范围 0–0.7。"},
        "magnitude_error": {"name": "最大星等误差", "tooltip": "限制星表视觉星等的误差。\n\n提高可接受精度较低的候选星；降低可选择测量更精确的星，但数量可能减少。\n\n仅在线比较星且选择 APASS 时可用；NOMAD 忽略此项。"},
        "annulus": {"name": "背景环方式", "tooltip": "选择如何设置背景环。\n\n手动：填写内外半径。\n自动：根据参考帧星点 FWHM 估计半径，需要能检测到星点。"},
        "inner": {"name": "背景环内半径（像素）", "tooltip": "设置背景环内边界。需要远离目标星时可提高；需要靠近目标采样时可降低。较大的环可能包含邻近星点。\n\n仅手动背景环可用，必须小于外半径。"},
        "outer": {"name": "背景环外半径（像素）", "tooltip": "设置背景环外边界。需要更多背景样本时可提高；需要减少远处结构影响时可降低。数值越大越需要远离图像边缘。\n\n仅手动背景环可用，必须大于内半径。"},
        "aperture_mode": {"name": "测光孔径方式", "tooltip": "选择星点测光孔径。\n\n动态：根据每颗星的 FWHM 和比例计算半径。\n固定：使用指定的像素半径。"},
        "aperture": {"name": "固定孔径（像素）", "tooltip": "设置固定测光孔径半径。星光被遗漏时可提高；背景混入过多时可降低。孔径较大可能包含更多噪声或邻近星点。\n\n仅固定孔径方式可用。"},
        "dynamic_ratio": {"name": "动态孔径比例", "tooltip": "设置孔径半径与星点半 FWHM 的比例。星光被遗漏时可提高；背景混入过多时可降低。比例越大可能包含更多噪声。\n\n仅动态孔径方式可用；Siril 接受 1–5。"},
        "gain": {"name": "备用增益（e−/ADU）", "tooltip": "设置 FITS 文件头缺少增益时使用的相机增益。应填写相机实际增益，错误值会影响测量不确定度。必须为正数。"},
        "minimum": {"name": "像素最小值", "tooltip": "设置像素有效范围的下限。提高可排除更多低值像素；降低可保留更多像素。必须小于最大值。"},
        "maximum": {"name": "像素最大值", "tooltip": "设置像素有效范围的上限。降低可排除更多接近饱和的像素；提高可允许更亮像素。必须大于最小值且不超过 65535。"}},
    "outputs": {"0": {"name": "光变结果 · 文件夹路径", "tooltip": "包含已验证 light_curve.dat 及可用时 PNG 曲线图的文件夹。"}},
}, load_node, {"id": "light_curve", "title": "Differential Light Curve", "title_zh": "差分光变曲线",
               "description": "Measure a target star against comparison stars over a sequence.", "description_zh": "在序列中相对比较星测量目标星的光变。",
               "search_aliases": ["light_curve", "photometry", "差分光变曲线"]})
