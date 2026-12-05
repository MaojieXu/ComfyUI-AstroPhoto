"""Offline Siril plate solving with per-frame success evidence."""

import math
import os
import re
import shutil
from pathlib import Path

from .._dependencies import errors, fits, paths, locations
from ..command_table import VERSION
from ..node_definition import NodeDefinition
from ..processing import prepare_result, publish_frame, run_script, script_target
from ..session import astrometry_setting, quote
from ..cli import SirilTemporaryDirectory, run_cli
from .wcs_edit import _read_image

SUMMARY = re.compile(r"(\d+) images successfully platesolved out of (\d+) included", re.IGNORECASE)
UPDATED = re.compile(r"(?m)^(?:log:\s*)?Image\s+(.+?)\s+platesolved and updated\s*$", re.IGNORECASE)
SKIPPED = re.compile(r"Image\s+(\d+)\s+already platesolved, skipping", re.IGNORECASE)
FAILED_FILE = re.compile(r"(?m)^(?:log:\s*)?Image\s+(.+?)\s+(?:did not solve|platesolved but could not be saved)", re.IGNORECASE)
FAILED_INDEX = re.compile(r"Image\s+(\d+):\s+no stars found", re.IGNORECASE)


def _optional_number(value, name, *, minimum=None, maximum=None, integer=False):
    if value == "":
        return None
    try:
        result = int(value) if integer else float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", f"Invalid {name}") from exc
    if (not math.isfinite(result) or (minimum is not None and result < minimum)
            or (maximum is not None and result > maximum)):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", f"Invalid {name}")
    return result


def solve_command(*, batch=False, solver="siril", catalog="auto", coordinates="", focal="", pixel_size="",
                  order="", radius="", force=False, downscale=False, blind_position=False, blind_resolution=False):
    if (solver not in {"siril", "local_asnet"} or catalog not in {"auto", "localgaia"}
            or any(type(value) is not bool for value in (force, downscale, blind_position, blind_resolution))):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid plate-solving mode")
    blind_position = solver == "local_asnet" and blind_position
    blind_resolution = solver == "local_asnet" and blind_resolution
    focal_value = None if blind_resolution else _optional_number(focal, "focal length", minimum=0)
    pixel_value = None if blind_resolution else _optional_number(pixel_size, "pixel size", minimum=0)
    if focal_value == 0 or pixel_value == 0:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Focal length and pixel size must be positive")
    order_value = _optional_number(order, "SIP order", minimum=1, maximum=5, integer=True)
    radius_value = _optional_number(radius, "search radius", minimum=0, maximum=30)
    args = ["seqplatesolve source_" if batch else "platesolve"]
    if coordinates and not blind_position:
        try:
            parts = coordinates.split(",")
            ra, dec = (float(value.strip()) for value in parts)
            if not (math.isfinite(ra) and math.isfinite(dec) and 0 <= ra < 360 and -90 <= dec <= 90):
                raise ValueError()
        except (ValueError, TypeError) as exc:
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Center must be RA,Dec in degrees") from exc
        args.append(f"{ra:.17g},{dec:.17g}")
    for name, value in (("focal", focal_value), ("pixelsize", pixel_value)):
        if value is not None and not (solver == "local_asnet" and blind_resolution):
            args.append(f"-{name}={value:.17g}")
    if order_value is not None:
        args.append(f"-order={order_value}")
    if radius_value is not None:
        args.append(f"-radius={radius_value:.17g}")
    if force:
        args.append("-force")
    if downscale:
        args.append("-downscale")
    args.append("-noreg" if batch else "-noflip")
    if solver == "local_asnet":
        args.append("-localasnet")
        if blind_position:
            args.append("-blindpos")
        if blind_resolution:
            args.append("-blindres")
    elif catalog == "localgaia":
        args.append("-catalog=localgaia")
    return " ".join(args)


def _no_online_fallback(log):
    lower = log.lower()
    if "local gaia catalog is unavailable" in lower or "offline: cannot download catalog" in lower:
        raise errors.StorageError("SIRIL_PLUGIN_NOT_CONFIGURED", "A local star catalogue is required in offline mode")


def _world(wcs, width, height):
    import numpy as np
    if not wcs.has_celestial or not np.isfinite(wcs.pixel_scale_matrix).all() or abs(np.linalg.det(wcs.pixel_scale_matrix)) == 0:
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Output does not contain a valid celestial WCS")
    points = np.array([[0., 0.], [width - 1., 0.], [0., height - 1.], [width - 1., height - 1.],
                       [(width - 1.) / 2, (height - 1.) / 2]])
    values = np.asarray(wcs.all_pix2world(points, 0), dtype=float)
    if not np.isfinite(values).all():
        raise errors.StorageError("SIRIL_FRAME_INVALID", "WCS coordinates are not finite")
    return values


def verify_solution(source, output, *, skipped=False):
    import numpy as np
    original, old_wcs = _read_image(source)
    result, new_wcs = _read_image(output)
    if original.shape != result.shape or not np.array_equal(original, result, equal_nan=True):
        raise errors.StorageError("SIRIL_FRAME_INVALID", "Plate solving changed image pixels")
    height, width = result.shape[-2:]
    actual = _world(new_wcs, width, height)
    if skipped:
        expected = _world(old_wcs, width, height)
        difference = actual - expected
        difference[:, 0] = (difference[:, 0] + 180.) % 360. - 180.
        if np.max(np.abs(difference)) > 1e-7:
            raise errors.StorageError("SIRIL_FRAME_INVALID", "Skipped frame's WCS changed")


def sequence_evidence(log, names, *, force):
    """Return verified command evidence keyed by staged filename, or reject conflicts."""
    _no_online_fallback(log)
    summary = SUMMARY.findall(log)
    if len(summary) != 1 or int(summary[0][1]) != len(names):
        raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot verify the sequence solve summary")
    normalized = {name.casefold(): name for name in names}
    evidence = {}
    for raw in UPDATED.findall(log):
        name = raw.strip().replace("\\", "/").rsplit("/", 1)[-1].casefold()
        if name not in normalized or name in evidence:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Conflicting sequence solve log")
        evidence[name] = "updated"
    for raw in SKIPPED.findall(log):
        index = int(raw) - 1
        if force or index < 0 or index >= len(names):
            raise errors.StorageError("SIRIL_RUN_FAILED", "Invalid skipped-frame evidence")
        name = names[index].casefold()
        if name in evidence:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Conflicting sequence solve log")
        evidence[name] = "skipped"
    failed_names = {raw.strip().replace("\\", "/").rsplit("/", 1)[-1].casefold() for raw in FAILED_FILE.findall(log)}
    for raw in FAILED_INDEX.findall(log):
        index = int(raw) - 1
        if index < 0 or index >= len(names):
            raise errors.StorageError("SIRIL_RUN_FAILED", "Invalid failed-frame evidence")
        failed_names.add(names[index].casefold())
    if set(evidence) & failed_names or int(summary[0][0]) != len(evidence):
        raise errors.StorageError("SIRIL_RUN_FAILED", "Conflicting sequence solve counts")
    return {normalized[name]: status for name, status in evidence.items()}


def _settings(solver):
    if solver == "local_asnet":
        if os.name == "nt":
            raise errors.StorageError("SIRIL_PLUGIN_NOT_CONFIGURED", "Siril 1.4.5 local Astrometry.net is unavailable on Windows until its shared script and path handling can be isolated safely")
        return [astrometry_setting(required=True)]
    return []


def _sequence_log(cli, work, commands, checkpoint, *, manage_process_tree=False):
    script = work / "command.ssf"
    script.write_text("\n".join((f"requires {VERSION}", *commands, "")), encoding="utf-8")
    configuration = work / "siril.config"
    configuration.touch(exist_ok=False)
    options = {"manage_process_tree": True} if manage_process_tree else {}
    return run_cli(cli, ["--offline", "--initfile", str(configuration), "-d", str(work), "-s", str(script)],
                   work, checkpoint, timeout=3600, log_directory=work, accepted_returncodes=(0, 1), **options)


def solve_image(runtime, software, image_path, scope_id, interrupted, **values):
    _, source = locations.resolve_input(runtime, image_path)
    command = solve_command(**values)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        options = {"manage_process_tree": True} if values.get("solver") == "local_asnet" else {}
        log = run_script(cli, work, work, ("setext fit", *_settings(values.get("solver", "siril")),
                         f"load {quote(source.as_posix())}", command, "save result"), checkpoint, timeout=3600, **options)
        _no_online_fallback(log)
        skipped = "already plate solved. Nothing will be done" in log
        if skipped and values.get("force", False):
            raise errors.StorageError("SIRIL_RUN_FAILED", "A forced solve was skipped")
        if not skipped and not any(value in log for value in ("solve succeeded.", "Plate solving warning:")):
            raise errors.StorageError("SIRIL_RUN_FAILED", "No successful plate-solving result was reported")
        result = work / "result.fit"
        verify_solution(source, result, skipped=skipped)
        return publish_frame(scope, work, result, checkpoint)


def solve_batch(runtime, software, folder_path, scope_id, interrupted, **values):
    from .cropping import crop_frames

    command = solve_command(batch=True, **values)
    settings = _settings(values.get("solver", "siril"))
    source = paths.canonicalize_root(folder_path)
    files = crop_frames(source)
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)
    with prepare_result(scope) as directory:
        work = Path(directory)
        target = scope.output(work, "folder_result")
        target.mkdir(parents=True)
        groups, failed = {}, 0
        for index, frame in enumerate(files, 1):
            checkpoint()
            try:
                info, _ = fits.inspect_fits(frame)
            except errors.StorageError as exc:
                if exc.code != "FITS_INVALID":
                    raise
                failed += 1
                continue
            groups.setdefault((info.width, info.height, info.channels, info.bitpix), []).append((index, frame))

        def attempt(items):
            if not items:
                return 0
            with SirilTemporaryDirectory(prefix="solve-", dir=work) as directory:
                staged = Path(directory)
                names = [f"source_{i:05}.fit" for i in range(1, len(items) + 1)]
                for (_, frame), name in zip(items, names, strict=True):
                    checkpoint()
                    shutil.copyfile(frame, staged / name)
                if len(items) == 1:
                    (staged / "source_.seq").write_text("S 'source_' 1 1 1 5 -1 6 0 0 0\nL -1\nI 1 1\n", encoding="ascii")
                options = {"manage_process_tree": True} if values.get("solver") == "local_asnet" else {}
                log = _sequence_log(cli, staged, ("setext fit", *settings, command), checkpoint, **options)
                try:
                    evidence = sequence_evidence(log, names, force=values.get("force", False))
                except errors.StorageError as exc:
                    if exc.code != "SIRIL_RUN_FAILED":
                        raise
                    evidence = {}
                remaining = []
                for (index, original), name in zip(items, names, strict=True):
                    status = evidence.get(name)
                    if status is None:
                        remaining.append((index, original))
                        continue
                    try:
                        verify_solution(original, staged / name, skipped=status == "skipped")
                    except errors.StorageError:
                        remaining.append((index, original))
                    else:
                        (staged / name).replace(target / f"solved_{index:05}.fit")
            if not remaining:
                return 0
            if len(items) == 1:
                return 1
            middle = max(1, len(remaining) // 2)
            return attempt(remaining[:middle]) + attempt(remaining[middle:])

        failed += sum(attempt(items) for items in groups.values())
        if failed == len(files):
            raise errors.StorageError("SIRIL_RUN_FAILED", "No frames were verified as plate solved")
        checkpoint()
        scope.publish(work, folders=(target,))
        return scope.output(scope.root, "folder_result"), {"total": len(files), "failed": failed}


DESCRIPTION = "Solve celestial coordinates for one image or a folder using a local astrometric solver."
DESCRIPTION_ZH = "使用本地星表或本地求解器为单张或一组图像解析天球坐标。"
ALIASES = ["platesolve", "seqplatesolve", "plate solve", "星空解析"]


def load_node():
    from comfy_api.latest import io
    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class PlateSolveNode(SirilNode):
        @classmethod
        def define_schema(cls):
            return io.Schema(node_id=DEFINITION.node_id, display_name="Plate Solve",
                category=COMMANDS["platesolve"].category, description=DESCRIPTION, search_aliases=ALIASES,
                inputs=[
                    ImagePath.Input("image_path", display_name="To solve · File path", optional=True,
                                    tooltip="Connect a single FITS image; use either a file or a folder."),
                    FolderPath.Input("folder_path", display_name="To solve · Folder path", optional=True,
                                     tooltip="Connect a folder of FITS images; use either a folder or a file."),
                    io.Combo.Input("solver", options=["siril", "local_asnet"], default="siril", display_name="Solver",
                        tooltip="Choose a local solver.\n\nSiril: use a locally installed star catalogue.\nAstrometry.net: use the configured local solver and index files; unavailable on Windows until Siril's shared script can be isolated safely.\n\nRemote catalogues are unavailable in offline mode."),
                    io.Combo.Input("catalog", options=["auto", "localgaia"], default="auto", display_name="Siril catalogue",
                        tooltip="Choose the local Siril catalogue.\n\nAuto: let Siril choose an installed local catalogue.\nLocal Gaia: require the local Gaia catalogue.\n\nOnly used with the Siril solver; remote fallback is rejected."),
                    io.String.Input("coordinates", default="", display_name="Center RA,Dec (°)",
                        tooltip="Set approximate J2000 right ascension and declination in decimal degrees, separated by a comma. Leave empty to use image metadata. Astrometry.net blind-position mode ignores this value."),
                    io.String.Input("focal", default="", display_name="Focal length (mm)",
                        tooltip="Set a positive focal length in millimeters. Leave empty to use FITS metadata or Siril settings. Astrometry.net blind-resolution mode ignores this value."),
                    io.String.Input("pixel_size", default="", display_name="Pixel size (μm)",
                        tooltip="Set a positive pixel size in micrometers. Leave empty to use FITS metadata or Siril settings. Astrometry.net blind-resolution mode ignores this value."),
                    io.String.Input("order", default="", display_name="SIP order",
                        tooltip="Set a distortion polynomial order from 1 to 5. Leave empty to use Siril's settings."),
                    io.String.Input("radius", default="", display_name="Search radius (°)",
                        tooltip="Set the search radius in degrees from 0 to 30. Leave empty to use Siril's settings. For Siril, 0 disables near search; Astrometry.net may require a nonzero radius."),
                    io.Boolean.Input("force", default=False, display_name="Resolve existing WCS",
                        tooltip="Control whether an existing WCS is solved again.\n\nOn: request a new solution.\nOff: keep an existing solution. A failed forced solve does not count the old solution as success."),
                    io.Boolean.Input("downscale", default=False, display_name="Downsample detection",
                        tooltip="Control whether Siril downsamples for star detection.\n\nOn: may speed up detection in large images.\nOff: use the original detection size."),
                    io.Boolean.Input("blind_position", default=False, display_name="Blind position",
                        tooltip="Control whether local Astrometry.net searches without a known center. Only used with Astrometry.net."),
                    io.Boolean.Input("blind_resolution", default=False, display_name="Blind resolution",
                        tooltip="Control whether local Astrometry.net searches without a known scale. Only used with Astrometry.net."),
                    cls.scope_input(),
                ],
                outputs=[ImagePath.Output(id="image_result", display_name="Solved · File path", tooltip="Plate-solved image for a file input."),
                         FolderPath.Output(id="folder_result", display_name="Solved · Folder path", tooltip="Successfully solved frames for a folder input.")],
                hidden=[io.Hidden.unique_id], is_output_node=True)

        @classmethod
        def execute(cls, image_path="", folder_path="", solver="siril", catalog="auto", coordinates="", focal="",
                    pixel_size="", order="", radius="", force=False, downscale=False, blind_position=False,
                    blind_resolution=False, astrophoto_result_scope=""):
            from comfy.model_management import throw_exception_if_processing_interrupted

            if bool(image_path) == bool(folder_path):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Connect exactly one file or folder")
            values = dict(solver=solver, catalog=catalog, coordinates=coordinates, focal=focal, pixel_size=pixel_size,
                          order=order, radius=radius, force=force, downscale=downscale, blind_position=blind_position,
                          blind_resolution=blind_resolution)
            storage = cls.storage()
            scope = cls.result_scope(astrophoto_result_scope, "platesolve")
            with storage.formal_processing:
                if folder_path:
                    result, report = solve_batch(storage, cls.runtime.processing_bundle.software, folder_path,
                        scope, throw_exception_if_processing_interrupted, **values)
                    return cls.path_output(None, result, ui={"astrophoto_batch": [report]})
                result = solve_image(storage, cls.runtime.processing_bundle.software, image_path,
                    scope, throw_exception_if_processing_interrupted, **values)
                return cls.path_output(result, None)

    return PlateSolveNode


DEFINITION = NodeDefinition("platesolve", "AstroPhotoSiril_platesolve", {
    "display_name": "星空解析", "description": DESCRIPTION_ZH,
    "inputs": {
        "image_path": {"name": "待解析 · 文件路径", "tooltip": "连接单张 FITS 图像，与文件夹输入二选一。"},
        "folder_path": {"name": "待解析 · 文件夹路径", "tooltip": "连接 FITS 文件夹，与文件输入二选一。"},
        "solver": {"name": "求解器", "tooltip": "选择本地求解器。\n\nSiril：使用已安装的本地星表。\nAstrometry.net：使用已配置的本地求解器和索引；在 Siril 共享脚本能够安全隔离前，Windows 暂不可用。\n\n离线模式不使用远程星表。"},
        "catalog": {"name": "Siril 星表", "tooltip": "选择 Siril 使用的本地星表。\n\n自动：由 Siril 选择已安装的本地星表。\n本地 Gaia：要求安装本地 Gaia 星表。\n\n仅 Siril 求解器使用；不允许自动回退到远程星表。"},
        "coordinates": {"name": "中心赤经,赤纬（°）", "tooltip": "设置近似 J2000 赤经和赤纬，使用十进制度数并以逗号分隔。留空使用图像元数据。Astrometry.net 盲位置模式忽略此值。"},
        "focal": {"name": "焦距（mm）", "tooltip": "设置大于 0 的焦距，单位为毫米；留空使用 FITS 元数据或 Siril 设置。Astrometry.net 盲分辨率模式忽略此值。"},
        "pixel_size": {"name": "像元大小（μm）", "tooltip": "设置大于 0 的像元大小，单位为微米；留空使用 FITS 元数据或 Siril 设置。Astrometry.net 盲分辨率模式忽略此值。"},
        "order": {"name": "SIP 阶数", "tooltip": "设置畸变多项式阶数，范围 1–5；留空使用 Siril 设置。"},
        "radius": {"name": "搜索半径（°）", "tooltip": "设置搜索半径，范围 0–30 度；留空使用 Siril 设置。Siril 的 0 表示关闭邻近搜索；Astrometry.net 可能需要非零半径。"},
        "force": {"name": "重新解析已有 WCS", "tooltip": "控制是否重新解析已有 WCS 的图像。\n\n开启：请求新的解析结果。\n关闭：保留已有解。强制重解失败时不会将旧解当作成功。"},
        "downscale": {"name": "降采样检测", "tooltip": "控制是否降采样后检测星点。\n\n开启：处理大图时可能加快检测。\n关闭：按原始尺寸检测。"},
        "blind_position": {"name": "盲解位置", "tooltip": "控制本地 Astrometry.net 是否在没有已知中心位置时搜索。仅该求解器可用。"},
        "blind_resolution": {"name": "盲解分辨率", "tooltip": "控制本地 Astrometry.net 是否在没有已知图像尺度时搜索。仅该求解器可用。"},
    },
    "outputs": {"0": {"name": "解析结果 · 文件路径", "tooltip": "单图输入的解析结果。"},
                "1": {"name": "解析结果 · 文件夹路径", "tooltip": "批量输入的成功解析帧。"}},
}, load_node, {"title": "Plate Solve", "title_zh": "星空解析", "description": DESCRIPTION,
               "description_zh": DESCRIPTION_ZH, "search_aliases": ALIASES})
