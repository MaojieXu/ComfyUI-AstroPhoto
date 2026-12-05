"""Register a folder with Siril and publish the verified frames."""

import math
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from sys import float_info

from .._dependencies import errors, paths
from ..batch import convert_frames
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote


TRANSFORMS = ("shift", "similarity", "affine", "homography")
LAYERS = ("red", "green", "blue")
OUTPUT_MODES = ("Interpolation", "Drizzle")
INTERPOLATIONS = ("none", "nearest", "cubic", "lanczos4", "linear", "area")
DRIZZLE_KERNELS = ("point", "turbo", "square", "gaussian", "lanczos2", "lanczos3")
MIN_STAR_PAIRS = 4
MIN_STARS = 100
MAX_STARS = 2000
MIN_SCALE = 0.1
MAX_SCALE = 3.0
REFERENCE_MODES = ("Default", "Manual", "Automatic")


@dataclass(frozen=True)
class RegistrationOptions:
    transform: str = "homography"
    layer: str = "green"
    minpairs: int = 10
    maxstars: int = 0
    scale: float = 1.0
    mode: str = "Interpolation"
    interp: str = "lanczos4"
    clamp: bool = True
    pixfrac: float = 1.0
    kernel: str = "square"
    flat: str = ""


def filter_registered_sequence(source, target, retained):
    """Keep frame indices and per-frame registration records aligned in Siril's v6 sequence."""
    lines = source.read_text(encoding="utf-8").splitlines()
    header = next((line for line in lines if line.startswith("S ")), "")
    match = re.fullmatch(r"(S 'reg_src_' )(\d+) (\d+) (\d+) (\d+) (-?\d+) 6 (\d+) (\d+) (\d+)", header)
    rows = [line.split() for line in lines if line.startswith("I ")]
    if not match or len(rows) != int(match[3]):
        raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot verify registration sequence metadata")
    indices = {old: new for new, old in enumerate(i for i, row in enumerate(rows) if int(row[1]) in retained)}
    if len(indices) != len(retained):
        raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot map retained registration frames")
    reference = indices.get(int(match[6]), -1)
    selected = sum(int(rows[i][2]) for i in indices)
    rewritten_header = (
        f"{match[1]}{min(retained)} {len(indices)} {selected} {match[5]} {reference} 6 {match[7]} {match[8]} {match[9]}"
    )
    result = []
    row_index = 0
    registration_counts = {}
    for line in lines:
        if line == header:
            result.append(rewritten_header)
        elif line.startswith("I "):
            if row_index in indices:
                result.append(line)
            row_index += 1
        elif re.match(r"R[0-9*] ", line):
            layer = line[:2]
            index = registration_counts.get(layer, 0)
            registration_counts[layer] = index + 1
            if index in indices:
                result.append(line)
        elif stats := re.fullmatch(r"(M[0-9*]-)(\d+)( .*)", line):
            if int(stats[2]) in indices:
                result.append(f"{stats[1]}{indices[int(stats[2])]}{stats[3]}")
        elif not line or line.startswith(("#", "L ")):
            result.append(line)
        else:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Unexpected registration sequence record")
    if not registration_counts or any(count != len(rows) for count in registration_counts.values()):
        raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot verify per-frame registration records")
    target.write_text("\n".join(result) + "\n", encoding="utf-8")


def register_folder(runtime, software, folder_path, scope_id, options, interrupted, *, reference_mode="Default", reference_file=""):
    source = paths.canonicalize_root(folder_path)
    if not source.is_dir():
        raise errors.StorageError("SOURCE_NOT_FOUND")
    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)

    if (
        options.transform not in TRANSFORMS
        or options.layer not in LAYERS
        or type(options.minpairs) is not int
        or options.minpairs < MIN_STAR_PAIRS
        or type(options.maxstars) is not int
        or (options.maxstars != 0 and not MIN_STARS <= options.maxstars <= MAX_STARS)
        or not math.isfinite(options.scale)
        or not MIN_SCALE <= options.scale <= MAX_SCALE
        or options.mode not in OUTPUT_MODES
        or options.interp not in INTERPOLATIONS
        or options.kernel not in DRIZZLE_KERNELS
        or not math.isfinite(options.pixfrac)
    ):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    args = [
        f"-transf={options.transform}",
        f"-layer={LAYERS.index(options.layer)}",
        f"-minpairs={options.minpairs}",
        f"-scale={options.scale:.17g}",
        "-prefix=reg_",
    ]
    if options.maxstars:
        args.append(f"-maxstars={options.maxstars}")
    if options.mode == "Drizzle":
        args.extend(("-drizzle", f"-pixfrac={options.pixfrac:.17g}", f"-kernel={options.kernel}"))
        if options.flat:
            flat_path = paths.checked_path(options.flat)
            if not flat_path.is_file():
                raise errors.StorageError("SOURCE_NOT_FOUND")
            args.append(quote(f"-flat={flat_path.as_posix()}"))
    else:
        args.append(f"-interp={options.interp}")
        if not options.clamp and options.interp in {"cubic", "lanczos4"}:
            args.append("-noclamp")
    if reference_mode not in REFERENCE_MODES:
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    with prepare_result(scope) as directory:
        work = Path(directory)
        sequence = work / "sequence"
        sequence.mkdir()
        conversion_work = work / "conversion"
        conversion_work.mkdir()
        original, conversion_failed = convert_frames(cli, source, conversion_work, sequence, checkpoint, runner=run_script)
        commands = []
        if reference_mode == "Manual":
            reference = paths.checked_path(source / reference_file)
            if reference.parent != source or not reference.is_file():
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Select a file in the input folder")
            report_path = sequence / "src_conversion.txt"
            # Siril names the frame sequence after the prefix, including its trailing underscore.
            # getref opens it and materializes the sequence file when conversion did not create it.
            seq_path = sequence / "src_.seq"
            metadata_work = work / "metadata"
            metadata_work.mkdir()
            run_script(cli, sequence, metadata_work, ("getref src",), checkpoint, timeout=3600)
            if not report_path.is_file() or not seq_path.is_file():
                raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot verify reference frame mapping")
            rows = re.findall(r"^'([^'\r\n]+)' -> '([^'\r\n]+)'$", report_path.read_text(encoding="utf-8"), re.M)
            matches = [Path(dest).name for origin, dest in rows if Path(origin).resolve() == reference.resolve()]
            indices = re.findall(r"^I\s+(\d+)\s+\d+", seq_path.read_text(encoding="utf-8"), re.M)
            if len(matches) != 1 or len(indices) != len(original):
                raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot verify reference frame mapping")
            match = re.fullmatch(r"src_(\d+)\.fit", matches[0], re.I)
            if not match or indices.count(str(int(match.group(1)))) != 1:
                raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot identify reference frame")
            commands.append(f"setref src {indices.index(str(int(match.group(1)))) + 1}")
        if reference_mode == "Automatic":
            detection = [arg for arg in args if arg.startswith(("-transf=", "-layer=", "-minpairs=", "-maxstars="))]
            output = [arg for arg in args if not arg.startswith(("-transf=", "-layer=", "-minpairs=", "-maxstars="))]
            output.append(f"-layer={LAYERS.index(options.layer)}")
            commands.extend((f"register src -2pass {' '.join(detection)}", f"seqapplyreg src {' '.join(output)}"))
        else:
            commands.append(f"register src {' '.join(args)}")
        log = run_script(cli, sequence, work, tuple(commands), checkpoint, timeout=3600)
        frames = sorted(sequence.glob("reg_src_*.fit"))
        summary = re.findall(r"Total:\s*(\d+) failed,\s*(\d+) registered\.", log)
        if len(summary) != 1:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot verify Siril registration results")
        failed, registered = map(int, summary[0])
        if reference_mode == "Automatic":
            exported = re.findall(r"Total:\s*(\d+) failed,\s*(\d+) exported\.", log)
            if len(exported) != 1:
                raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot verify applied registration results")
            apply_failed, applied = map(int, exported[0])
            if apply_failed + applied != registered:
                raise errors.StorageError("SIRIL_RUN_FAILED", "Registration and export counts do not match")
            failed += apply_failed
            registered = applied
        if not original or not frames or failed + registered != len(original) or len(frames) != registered:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril registration counts do not match output files")
        if not {frame.name for frame in frames} <= {f"reg_{frame.name}" for frame in original}:
            raise errors.StorageError("SIRIL_RUN_FAILED", "Cannot map registered frames to their inputs")
        if options.mode == "Drizzle":
            weighted = [frame for frame in frames if (sequence / "drizztmp" / frame.name).is_file()]
            failed += len(frames) - len(weighted)
            frames = weighted
            if not frames:
                raise errors.StorageError("SIRIL_RUN_FAILED", "Missing Drizzle weights for all registered frames")
        target = scope.output(work, "folder_result")
        target.mkdir(parents=True)
        for frame in frames:
            checkpoint()
            if options.mode == "Drizzle":
                weight = sequence / "drizztmp" / frame.name
                (target / "drizztmp").mkdir(exist_ok=True)
                shutil.copyfile(weight, target / "drizztmp" / frame.name)
            frame.replace(target / frame.name)
        output_sequence = sequence / "reg_src_.seq"
        if not output_sequence.is_file():
            raise errors.StorageError("SIRIL_RUN_FAILED", "Missing registration sequence metadata")
        if len(frames) != registered:
            retained = {int(frame.stem.removeprefix("reg_src_")) for frame in frames}
            filter_registered_sequence(output_sequence, target / output_sequence.name, retained)
        else:
            shutil.copyfile(output_sequence, target / output_sequence.name)
        checkpoint()
        scope.publish(work, folders=(target,))
        return scope.output(scope.root, "folder_result"), {
            "total": len(original) + conversion_failed, "registered": len(frames), "failed": failed + conversion_failed,
        }


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class SirilRegistrationNode(SirilNode):
        command = COMMANDS["register"]

        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name="Register Images",
                category=COMMANDS["register"].category,
                search_aliases=COMMANDS["register"].search_aliases,
                description="Align deep-sky images using stars.",
                inputs=[
                    FolderPath.Input("folder_path", display_name="To register · Folder path", tooltip='Connect the folder containing the deep-sky frames to align to the reference.'),
                    ImagePath.Input("flat", display_name="Flat · File path", optional=True, tooltip='Connect a matching master flat to weight input pixels.\n\nOptional; used only in Drizzle mode.'),
                    io.Combo.Input("reference_mode", options=list(REFERENCE_MODES), default="Default", display_name="Reference frame", tooltip='Choose the alignment reference.\n\nDefault: use the sequence reference.\nManual: select a frame in the input folder.\nAutomatic: select by image quality and framing.\n\nReference image is available only in Manual mode.'),
                    io.Custom("ASTRO_REFERENCE_FILE").Input("reference_file", display_name="Reference file", tooltip='Select the reference image from the input folder. Available only in Manual reference mode.'),
                    io.Combo.Input(
                        "transform",
                        options=list(TRANSFORMS),
                        default=RegistrationOptions.transform,
                        display_name="Transformation",
                     tooltip='Choose the geometric transformation used to align stars.\n\nShift: position only.\nSimilarity: position, rotation and scale.\nAffine: also permits shear.\nHomography: also handles perspective.\n\nMore flexible models require reliable matches. No interpolation forces Shift.'),
                    io.Combo.Input("layer", options=list(LAYERS), default=RegistrationOptions.layer, display_name="Star detection channel", tooltip='Choose the color channel used for star detection.\n\nRed: use red.\nGreen: use green.\nBlue: use blue.\n\nChoose the channel with clear stars. Ignored for monochrome images; CFA Drizzle uses green pixels.'),
                    io.Int.Input(
                        "minpairs",
                        default=RegistrationOptions.minpairs,
                        min=MIN_STAR_PAIRS,
                        max=2147483647,
                        display_name="Minimum star pairs",
                     tooltip='Set the minimum matched star pairs per frame; frames below it are excluded.\n\nIf weak fields fail, try lowering it and inspect the alignment; if matches are unreliable, try raising it.\n\nLower values may retain more frames but permit less reliable matches; higher values may exclude more frames.'),
                    io.Int.Input(
                        "maxstars",
                        default=RegistrationOptions.maxstars,
                        min=0,
                        max=MAX_STARS,
                        display_name="Maximum stars",
                        tooltip="Set the maximum number of stars detected per frame.\n\nIf matching lacks stars, try increasing it; if matching is sufficient but slow, try decreasing it.\n\nMore stars can improve matching accuracy but take longer. 0 uses Siril's default; otherwise use 100–2000.",
                    ),
                    io.Float.Input(
                        "scale", default=RegistrationOptions.scale, min=MIN_SCALE, max=MAX_SCALE, step=0.01, display_name="Output scale"
                    , tooltip='Set the output scale relative to the input.\n\nUse above 1 to enlarge or below 1 to reduce. Enlargement uses more storage and does not guarantee new detail.\n\n1 keeps the original size; range: 0.1–3.'),
                    io.Combo.Input("mode", options=list(OUTPUT_MODES), default=RegistrationOptions.mode, display_name="Output method", tooltip='Choose how aligned images are generated.\n\nInterpolation: use ordinary interpolation.\nDrizzle: consider for undersampled images with sufficient dithered frames.\n\nColor Drizzle requires undebayered input; keep the generated weights for stacking.'),
                    io.Combo.Input(
                        "interp",
                        options=list(INTERPOLATIONS),
                        default=RegistrationOptions.interp,
                        display_name="Interpolation",
                     tooltip='Choose how pixel values are calculated.\n\nNone: whole-pixel shift; forces Shift.\nNearest: fast, but may look blocky.\nCubic: may preserve detail but produce ringing.\nLanczos4: may preserve detail but produce ringing.\nLinear: generally smoother but may lose detail.\nArea: use area interpolation.\n\nAvailable only in Interpolation mode.'),
                    io.Boolean.Input("clamp", default=RegistrationOptions.clamp, display_name="Clamp interpolation", tooltip='Control whether interpolation overshoot is limited.\n\nOn: limit overshoot to reduce artifacts.\nOff: allow overshoot, which may affect detail and cause artifacts.\n\nAvailable only for Cubic or Lanczos4 in Interpolation mode.'),
                    io.Float.Input(
                        "pixfrac",
                        default=RegistrationOptions.pixfrac,
                        min=-float_info.max,
                        max=float_info.max,
                        step=0.01,
                        round=False,
                        display_name="Pixel fraction",
                     tooltip='Set the input pixel fraction distributed by Drizzle.\n\nWith sufficient dithered coverage, try a smaller value; if coverage is sparse or holes appear, try a larger value.\n\nSmaller values may leave holes; larger values improve coverage but may smooth detail.\n\nAvailable only in Drizzle mode.'),
                    io.Combo.Input(
                        "kernel",
                        options=list(DRIZZLE_KERNELS),
                        default=RegistrationOptions.kernel,
                        display_name="Drizzle kernel",
                     tooltip='Choose how Drizzle distributes input pixels.\n\nPoint: point kernel.\nTurbo: turbo kernel.\nSquare: square kernel.\nGaussian: Gaussian kernel.\nLanczos2: second-order Lanczos kernel.\nLanczos3: third-order Lanczos kernel.\n\nDetail, smoothness and artifacts depend on sampling and frame coverage. Available only in Drizzle mode.'),
                    cls.scope_input(),
                ],
                outputs=[FolderPath.Output(id="folder_result", display_name="Registered · Folder path", tooltip="Folder containing registered images and registration data.")],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(
            cls,
            folder_path,
            transform=RegistrationOptions.transform,
            layer=RegistrationOptions.layer,
            minpairs=RegistrationOptions.minpairs,
            maxstars=RegistrationOptions.maxstars,
            scale=RegistrationOptions.scale,
            mode=RegistrationOptions.mode,
            interp=RegistrationOptions.interp,
            clamp=RegistrationOptions.clamp,
            pixfrac=RegistrationOptions.pixfrac,
            kernel=RegistrationOptions.kernel,
            flat=RegistrationOptions.flat,
            astrophoto_result_scope="",
            reference_mode="Default",
            reference_file="",
        ):
            from comfy.model_management import throw_exception_if_processing_interrupted

            owner = cls.result_scope(astrophoto_result_scope, "register")
            storage = cls.storage()
            with storage.formal_processing:
                result, report = register_folder(
                    storage,
                    cls.runtime.processing_bundle.software,
                    folder_path,
                    owner,
                    RegistrationOptions(
                        transform=transform,
                        layer=layer,
                        minpairs=minpairs,
                        maxstars=maxstars,
                        scale=scale,
                        mode=mode,
                        interp=interp,
                        clamp=clamp,
                        pixfrac=pixfrac,
                        kernel=kernel,
                        flat=flat,
                    ),
                    throw_exception_if_processing_interrupted,
                    reference_mode=reference_mode,
                    reference_file=reference_file,
                )
            return cls.path_output(result, ui={"astrophoto_registration": [report]})

    return SirilRegistrationNode


DEFINITION = NodeDefinition(
    "register",
    "AstroPhotoSiril_register",
    {
        "display_name": "星点对齐",
        "description": "使用星点对齐深空图像；彩色图像使用 Drizzle 时应在去马赛克前处理。",
        "inputs": {
            "folder_path": {"name": "待配准 · 文件夹路径", "tooltip": "连接包含待对齐深空图像的文件夹，图像将对齐到参考帧。"},
            "flat": {"name": "平场主帧 · 文件路径", "tooltip": "连接匹配的平场主帧，用于对输入像素加权。\n\n此输入可选，仅输出方式为 Drizzle 时使用。"},
            "reference_mode": {"name": "参考帧策略", "tooltip": "选择对齐时使用的参考帧。\n\n默认：使用序列参考帧。\n手动：从输入文件夹选择参考帧。\n自动：根据图像质量和构图选择参考帧。\n\n仅选择手动时可指定参考图像。"},
            "reference_file": {"name": "参考图像", "tooltip": "从输入文件夹中选择参考图像。仅参考帧策略选择手动时可用。"},
            "transform": {"name": "变换模型", "tooltip": "选择对齐星点时使用的几何变换。\n\n平移：仅调整位置。\n相似变换：还可调整旋转和缩放。\n仿射变换：还可处理剪切。\n单应变换：还可处理透视变化。\n\n更灵活的模型需要可靠的星点匹配；选择无插值时强制使用平移。"},
            "layer": {"name": "星点检测通道", "tooltip": "选择用于检测星点的彩色通道。\n\n红色：使用红色通道。\n绿色：使用绿色通道。\n蓝色：使用蓝色通道。\n\n选择星点清晰的通道。单通道图像忽略此选项；CFA Drizzle 使用绿色像素。"},
            "minpairs": {"name": "最少匹配星点对", "tooltip": "控制每帧与参考帧所需的最少匹配星点对数；不足的帧会被排除。\n\n暗弱星场匹配失败时，可尝试降低并检查结果；匹配不可靠时，可尝试提高。\n\n数值越小可能保留更多帧，但匹配可靠性可能降低；数值越大要求越严格，也可能排除更多帧。"},
            "maxstars": {"name": "最多检测星点数", "tooltip": "控制每帧最多检测的星点数。\n\n匹配星点不足时，可尝试提高；匹配已足够但处理较慢时，可尝试降低。\n\n检测更多星点可能提高匹配精度，但会增加耗时。0 表示使用 Siril 默认值；指定时范围为 100–2000。"},
            "scale": {"name": "输出缩放", "tooltip": "控制输出图像相对于输入的缩放比例。\n\n需要放大时使用大于 1 的值，需要缩小时使用小于 1 的值。放大会增加存储消耗，不保证产生新的真实细节。\n\n1 保持原尺寸；范围为 0.1–3。"},
            "mode": {"name": "输出方式", "tooltip": "选择如何生成对齐后的图像。\n\n插值：使用普通插值进行配准。\nDrizzle：欠采样且有足够抖动帧时可考虑使用。\n\n彩色图像使用 Drizzle 时，输入必须尚未去马赛克；后续叠加需要保留生成的权重。"},
            "interp": {"name": "插值方法", "tooltip": "选择变换时计算像素值的方法。\n\n无：按整像素平移，强制使用平移模型。\n最近邻：速度较快，但图像可能呈块状。\n双三次：可能保留细节，但可能产生振铃。\nLanczos4：可能保留细节，但可能产生振铃。\n线性：通常较平滑，但可能损失细节。\n区域：使用区域插值。\n\n仅输出方式为插值时可用。"},
            "clamp": {"name": "限制插值范围", "tooltip": "控制是否限制插值过冲。\n\n开启：限制过冲，有助于减少伪影。\n关闭：允许过冲，可能影响细节并产生伪影。\n\n仅输出方式为插值且插值方法为双三次或 Lanczos4 时可用。"},
            "pixfrac": {"name": "像素比例", "tooltip": "控制 Drizzle 中每个输入像素分布的比例。\n\n抖动覆盖充分时，可尝试减小；覆盖不足或出现空洞时，可尝试增大。\n\n数值较小可能产生空洞；数值较大有助于覆盖，但可能使细节更平滑。\n\n仅输出方式为 Drizzle 时可用。"},
            "kernel": {"name": "Drizzle 核函数", "tooltip": "选择 Drizzle 分布输入像素时使用的核函数。\n\n点：点核。\nTurbo：Turbo 核。\n方形：方形核。\n高斯：高斯核。\nLanczos2：二阶 Lanczos 核。\nLanczos3：三阶 Lanczos 核。\n\n细节、平滑度和伪影的取舍取决于采样和帧覆盖情况。仅输出方式为 Drizzle 时可用。"},
        },
        "outputs": {"0": {"name": "配准结果 · 文件夹路径", "tooltip": "包含对齐后图像及配准数据的文件夹路径。"}},
    },
    load_node,
)
