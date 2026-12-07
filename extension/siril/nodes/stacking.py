"""Siril image stacking and publication of its optional rejection maps."""

import math
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from .._dependencies import errors, paths
from ..node_definition import NodeDefinition
from ..processing import prepare_result, run_script, script_target
from ..session import quote


METHODS = ("sum", "min", "max", "median", "mean")
REJECTIONS = ("none", "percentile", "sigma", "median", "winsorized", "linear", "generalized", "mad")
MAP_MODES = ("none", "merged", "separate")
NORMALIZATIONS = ("default", "none", "add", "mul", "addscale", "mulscale")
WEIGHTS = ("none", "noise", "nbstars", "wfwhm")

@dataclass(frozen=True)
class StackOptions:
    method: str = "sum"
    rejection: str = "none"
    low: str = ""
    high: str = ""
    maps: str = "none"
    normalization: str = "default"
    fastnorm: bool = False
    weight: str = "none"
    feather: int = 0
    rgb_equal: bool = False
    maximize: bool = False
    overlap: bool = False
    upscale: bool = False
    output_norm: bool = False
    bits32: bool = False


def stack_folder(runtime, software, folder_path, scope_id, options, interrupted):
    source = paths.canonicalize_root(folder_path)
    if not source.is_dir():
        raise errors.StorageError("SOURCE_NOT_FOUND")
    method = options.method
    rejection = options.rejection
    maps = options.maps
    normalization = options.normalization
    weight = options.weight
    if (
        method not in METHODS
        or rejection not in REJECTIONS
        or maps not in MAP_MODES
        or normalization not in NORMALIZATIONS
        or weight not in WEIGHTS
    ):
        raise errors.StorageError("INVALID_SIRIL_PARAMETERS")
    args = [method]
    if method == "mean":
        args.append(rejection)
        if rejection != "none":
            try:
                low, high = (float(options.low), float(options.high))
            except (TypeError, ValueError) as exc:
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Both rejection thresholds are required") from exc
            if not all(math.isfinite(v) and v >= 0 for v in (low, high)) or (
                rejection in {"percentile", "generalized"} and max(low, high) > 1
            ):
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Invalid rejection thresholds")
            if maps != "none" and low == high == 0:
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Rejection maps require a nonzero threshold")
            args.extend((format(low, ".17g"), format(high, ".17g")))
            if maps != "none":
                args.append("-rejmap" if maps == "merged" else "-rejmaps")
        elif maps != "none":
            raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Rejection maps require rejection")
        if weight != "none":
            if weight == "noise" and (normalization in {"none", "default"} or options.overlap):
                raise errors.StorageError(
                    "INVALID_SIRIL_PARAMETERS", "Noise weighting requires normalization without overlap normalization"
                )
            args.append("-weight=" + weight)
        if options.feather:
            args.append(f"-feather={options.feather}")
        if options.overlap:
            if not options.maximize:
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Overlap normalization requires maximize")
            args.append("-overlap_norm")
    if method in {"median", "mean"}:
        if normalization == "none":
            args.append("-nonorm")
        elif normalization != "default":
            args.append("-norm=" + normalization)
        if normalization not in {"default", "none"}:
            if options.fastnorm:
                args.append("-fastnorm")
            if options.rgb_equal:
                args.append("-rgb_equal")
        if options.output_norm:
            args.append("-output_norm")
    if method != "median":
        if options.maximize:
            args.append("-maximize")
        if options.upscale:
            args.append("-upscale")
    if options.bits32:
        args.append("-32b")

    cli, checkpoint = script_target(runtime, software, interrupted)
    scope = runtime.node_results.for_scope(scope_id)

    with prepare_result(scope) as directory:
        work = Path(directory)
        seqdir = work / "sequence"
        seqdir.mkdir()
        sequences = list(source.glob("*.seq"))
        if len(sequences) > 1:
            raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Multiple sequences found")
        if sequences:
            seq = sequences[0]
            header = next((line for line in seq.read_text(encoding="utf-8").splitlines() if line.startswith("S ")), "")
            drizzled = bool(header and header.split()[-1] == "1")
            if drizzled and options.upscale and method != "median":
                raise errors.StorageError("INVALID_SIRIL_PARAMETERS", "Cannot upscale an already drizzled sequence")
            if drizzled and not (source / "drizztmp").is_dir():
                raise errors.StorageError("SIRIL_RUN_FAILED", "Missing Drizzle weights")
            for file in source.iterdir():
                if file.is_file():
                    shutil.copyfile(file, seqdir / file.name)
            if (source / "drizztmp").is_dir():
                shutil.copytree(source / "drizztmp", seqdir / "drizztmp")
            seqname = seq.stem
        else:
            if options.maximize or options.upscale or (method == "mean" and weight in {"nbstars", "wfwhm"}):
                raise errors.StorageError("INVALID_SIRIL_ARGUMENTS", "Selected options require registration data")
            conversion = work / "conversion"
            conversion.mkdir()
            conversion_log = run_script(
                cli, source, conversion, (f"convert src {quote('-out=' + seqdir.as_posix())}",), checkpoint, timeout=3600
            )
            if re.search(r"\b[1-9]\d* failed\)", conversion_log):
                raise errors.StorageError("SIRIL_RUN_FAILED", "Siril could not convert every input image")
            if not any(seqdir.glob("src_*.fit")):
                raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not convert any frames for stacking")
            seqname = "src_"
        result = seqdir / "stacked.fit"
        log = run_script(
            cli, seqdir, work, (f"stack {quote(seqname)} {' '.join(args)} {quote('-out=' + result.as_posix())}",), checkpoint, timeout=3600
        )
        if any(
            message in log
            for message in ("No registration data in the sequence", "ignoring weights", "Drizzle file", "drizzle weights are missing")
        ):
            raise errors.StorageError("SIRIL_RUN_FAILED", "Siril did not complete the stacking step.")
        produced = {"stacked_image": result}
        if method == "mean" and maps != "none":
            names = {
                "merged": {"rejection_map": "stacked_low+high_rejmap"},
                "separate": {"rejection_map_low": "stacked_low_rejmap", "rejection_map_high": "stacked_high_rejmap"},
            }[maps]
            for port, name in names.items():
                matches = list(seqdir.glob(name + ".*"))
                if len(matches) != 1:
                    raise errors.StorageError("SIRIL_RUN_FAILED", "Missing rejection map: " + name)
                produced[port] = matches[0]
        if any(not file.is_file() for file in produced.values()):
            raise errors.StorageError("SIRIL_RUN_FAILED", "Missing stacking output")
        published = {}
        for port, file in produced.items():
            dest = scope.output(work, port, "result" + file.suffix)
            dest.parent.mkdir(parents=True, exist_ok=True)
            file.replace(dest)
            published[port] = dest
        checkpoint()
        scope.publish(work, files=tuple(published.values()))
        return {port: scope.output(scope.root, port, file.name) for port, file in published.items()}


def load_node():
    from comfy_api.latest import io

    from ..commands import COMMANDS
    from ..node import FolderPath, ImagePath, SirilNode

    class SirilStackNode(SirilNode):
        command = COMMANDS["stack"]

        @classmethod
        def define_schema(cls):
            return io.Schema(
                node_id=DEFINITION.node_id,
                display_name="Stack Images",
                category=cls.command.category,
                search_aliases=cls.command.search_aliases,
                description="Combine a folder of images into one stacked image, with optional rejection maps.",
                inputs=[
                    FolderPath.Input("folder_path", display_name="To stack · Folder path", tooltip='Connect the images to stack. Registered sequences must retain their sequence and Drizzle weight files.'),
                    io.Combo.Input(
                        "method",
                        options=list(METHODS),
                        default=StackOptions.method,
                        display_name="Stacking method",
                        tooltip='Choose how input frames are combined.\n\nSum: accumulate pixel values.\nMinimum: select the lowest value at each pixel.\nMaximum: select the highest value at each pixel.\nMedian: use the median, which is less sensitive to outliers.\nMean: average the values; enable rejection to suppress outliers such as satellite trails.\n\nThe method determines which other controls are available.',
                    ),
                    io.Combo.Input(
                        "rejection",
                        options=list(REJECTIONS),
                        default=StackOptions.rejection,
                        display_name="Rejection algorithm",
                        tooltip='Choose how outlier pixels are rejected before averaging.\n\nNone: do not reject.\nPercentile: percentile rejection.\nSigma: sigma clipping.\nMedian clipping: median clipping.\nWinsorized: Winsorized clipping.\nLinear fit: linear-fit clipping.\nGESD: generalized extreme Studentized deviate test.\nk-MAD: k-MAD clipping.\n\nAvailable only for mean stacking. Set both thresholds when rejection is enabled; use rejection maps to inspect the result.',
                    ),
                    io.String.Input(
                        "low",
                        default=StackOptions.low,
                        display_name="Low threshold",
                        tooltip='Set the threshold for rejecting unusually low pixel values.\n\nFor sigma-based methods, try a lower threshold if low outliers remain; try a higher one if valid pixels are rejected. Lower values usually reject more aggressively and can remove valid data; higher values are more conservative but may leave outliers.\n\nAvailable for mean stacking with rejection. Percentile and generalized thresholds use 0–1 and have algorithm-specific meanings; other thresholds must be nonnegative.',
                    ),
                    io.String.Input(
                        "high",
                        default=StackOptions.high,
                        display_name="High threshold",
                        tooltip='Set the threshold for rejecting unusually high pixel values.\n\nFor sigma-based methods, try a lower threshold if bright trails remain; try a higher one if valid pixels are rejected. Lower values usually reject more aggressively and can remove valid data; higher values are more conservative but may leave outliers.\n\nAvailable for mean stacking with rejection. Percentile and generalized thresholds use 0–1 and have algorithm-specific meanings; other thresholds must be nonnegative.',
                    ),
                    io.Combo.Input(
                        "maps",
                        options=list(MAP_MODES),
                        default=StackOptions.maps,
                        display_name="Rejection maps",
                        tooltip='Choose whether to generate maps showing rejected pixels.\n\nNone: do not generate maps.\nCombined: combine low and high rejections in one map.\nSeparate: generate separate low and high maps.\n\nAvailable only for mean stacking with rejection; the two thresholds cannot both be 0.',
                    ),
                    io.Combo.Input(
                        "normalization",
                        options=list(NORMALIZATIONS),
                        default=StackOptions.normalization,
                        display_name="Input normalization",
                        tooltip='Choose how input frames are normalized before stacking.\n\nDefault: omit the option; Siril 1.4.5 initializes without normalization.\nNone: disable normalization.\nAdditive: correct background offsets.\nMultiplicative: correct multiplicative differences.\nAdditive with scaling: additive normalization with scale adjustment.\nMultiplicative with scaling: multiplicative normalization with scale adjustment.\n\nAvailable for median or mean. Fast normalization, RGB background equalization and noise weighting require an explicit normalization method.',
                    ),
                    io.Boolean.Input("fastnorm", default=StackOptions.fastnorm, display_name="Fast normalization", tooltip='Control whether faster estimators are used for normalization.\n\nOn: may reduce processing time for many frames, but results may differ from the default estimators.\nOff: use the default estimators.\n\nAvailable for median or mean after selecting an explicit normalization method.'),
                    io.Combo.Input(
                        "weight",
                        options=list(WEIGHTS),
                        default=StackOptions.weight,
                        display_name="Frame weighting",
                        tooltip='Choose how much each frame contributes to mean stacking.\n\nNone: do not apply weighting.\nNoise: give more weight to frames with less background noise.\nStar count: use the number of stars measured during registration.\nWeighted FWHM: use weighted FWHM measured during registration.\n\nAvailable only for mean. Star-based weights require registration data; noise requires explicit normalization and cannot be combined with overlap normalization.',
                    ),
                    io.Int.Input("feather", default=StackOptions.feather, min=0, max=2000, display_name="Edge feather (px)", tooltip='Set the width in pixels over which frame edges are feathered.\n\nIf frame boundaries are visible, try increasing it; if edge contributions are reduced too much, try decreasing it. Larger values affect a wider edge area; smaller values affect a narrower area.\n\n0 disables feathering. Available only for mean stacking.'),
                    io.Boolean.Input("rgb_equal", default=StackOptions.rgb_equal, display_name="Equalize RGB background", tooltip='Control whether color image backgrounds are equalized during normalization.\n\nOn: consider when the background has a color cast and no later color calibration is planned; background color may change.\nOff: do not apply RGB background equalization.\n\nAvailable for median or mean after selecting an explicit normalization method.'),
                    io.Boolean.Input("maximize", default=StackOptions.maximize, display_name="Maximize framing", tooltip='Control whether the output canvas covers all registered frames.\n\nOn: retain the full coverage when frames are shifted; edge regions may have fewer contributing frames.\nOff: do not expand the canvas to include all frames.\n\nRequires registration data and is unavailable for median stacking.'),
                    io.Boolean.Input("overlap", default=StackOptions.overlap, display_name="Overlap normalization", tooltip='Control whether normalization coefficients are calculated from overlapping image areas.\n\nOn: use overlapping areas for normalization.\nOff: use the full images.\n\nAvailable only for mean with Maximize framing enabled; cannot be combined with noise weighting.'),
                    io.Boolean.Input("upscale", default=StackOptions.upscale, display_name="Upscale 2×", tooltip='Control whether registration data is used to double the image dimensions.\n\nOn: create a larger output, requiring more storage without guaranteeing new detail.\nOff: keep the normal output scale.\n\nRequires registration data; unavailable for median stacking or already-drizzled input.'),
                    io.Boolean.Input("output_norm", default=StackOptions.output_norm, display_name="Normalize output", tooltip='Control whether the stacked output is rescaled to 0–1.\n\nOn: rescale the output values to 0–1.\nOff: do not apply output normalization.\n\nAvailable only for median or mean stacking.'),
                    io.Boolean.Input("bits32", default=StackOptions.bits32, display_name="32-bit output", tooltip="Control whether the output is saved as 32-bit floating point.\n\nOn: override Siril's bit-depth setting and save 32-bit floating values; useful for further processing and usually increases file size.\nOff: use Siril's configured bit depth."),
                    cls.scope_input(),
                ],
                outputs=[
                    ImagePath.Output(id="stacked_image", display_name="Stacked · File path", tooltip="Path of the stacked image."),
                    ImagePath.Output(id="rejection_map", display_name="Combined rejection · File path", tooltip="Path of the combined rejection map when requested."),
                    ImagePath.Output(id="rejection_map_low", display_name="Low rejection · File path", tooltip="Path of the low rejection map when separate maps are requested."),
                    ImagePath.Output(id="rejection_map_high", display_name="High rejection · File path", tooltip="Path of the high rejection map when separate maps are requested."),
                ],
                hidden=[io.Hidden.unique_id],
                is_output_node=True,
            )

        @classmethod
        def execute(
            cls,
            folder_path,
            method=StackOptions.method,
            rejection=StackOptions.rejection,
            low=StackOptions.low,
            high=StackOptions.high,
            maps=StackOptions.maps,
            normalization=StackOptions.normalization,
            fastnorm=StackOptions.fastnorm,
            weight=StackOptions.weight,
            feather=StackOptions.feather,
            rgb_equal=StackOptions.rgb_equal,
            maximize=StackOptions.maximize,
            overlap=StackOptions.overlap,
            upscale=StackOptions.upscale,
            output_norm=StackOptions.output_norm,
            bits32=StackOptions.bits32,
            astrophoto_result_scope="",
        ):
            from comfy.model_management import throw_exception_if_processing_interrupted

            owner = cls.result_scope(astrophoto_result_scope, "stack")
            storage = cls.storage()
            options = StackOptions(
                method=method,
                rejection=rejection,
                low=low,
                high=high,
                maps=maps,
                normalization=normalization,
                fastnorm=fastnorm,
                weight=weight,
                feather=feather,
                rgb_equal=rgb_equal,
                maximize=maximize,
                overlap=overlap,
                upscale=upscale,
                output_norm=output_norm,
                bits32=bits32,
            )
            with storage.formal_processing:
                result = stack_folder(
                    storage, cls.runtime.processing_bundle.software, folder_path, owner, options, throw_exception_if_processing_interrupted
                )
            return cls.path_output(
                *(result.get(port) for port in ("stacked_image", "rejection_map", "rejection_map_low", "rejection_map_high"))
            )

    return SirilStackNode


DEFINITION = NodeDefinition(
    "stack",
    "AstroPhotoSiril_stack",
    {
        "display_name": "图像叠加",
        "description": "将一组图像叠加成一张图像，可输出剔除图。",
        "inputs": {
            "folder_path": {"name": "待叠加 · 文件夹路径", "tooltip": '选择待叠加图像所在的文件夹；配准结果需保留其序列和权重。'},
            "method": {"name": "叠加方式", "tooltip": "选择如何合并各帧像素。\n\n求和：累加像素值。\n最小值：选取各帧同一位置的最小值。\n最大值：选取各帧同一位置的最大值。\n中位数：取中位数，对异常值较不敏感。\n平均：取平均值，可启用剔除以抑制卫星轨迹等异常值。\n\n叠加方式决定其他参数是否可用。"},
            "rejection": {"name": "剔除算法", "tooltip": "选择平均叠加前剔除异常像素的方法。\n\n无：不剔除。\n百分位：按百分位剔除。\nSigma 剔除：按标准差剔除。\n中位数剔除：使用中位数剔除。\n温莎化：使用温莎化剔除。\n线性拟合：使用线性拟合剔除。\n广义极端学生化偏差：使用广义极端学生化偏差检验。\nk-MAD：使用 k-MAD 剔除。\n\n仅平均叠加可用。启用剔除后需设置两个阈值，可结合剔除图检查结果。"},
            "low": {"name": "低值阈值", "tooltip": "控制异常低像素值的剔除阈值。\n\n对于 Sigma 类方法，仍有异常低值时可尝试降低；有效像素被误剔除时可尝试提高。阈值越小通常剔除越积极，但可能误剔除；越大越保守，但可能遗漏异常值。\n\n仅平均叠加且启用剔除时可用。百分位和广义极端学生化偏差的范围为 0–1，具体含义取决于算法；其他阈值不能为负。"},
            "high": {"name": "高值阈值", "tooltip": "控制异常高像素值的剔除阈值。\n\n对于 Sigma 类方法，仍有亮轨迹时可尝试降低；有效像素被误剔除时可尝试提高。阈值越小通常剔除越积极，但可能误剔除；越大越保守，但可能遗漏异常值。\n\n仅平均叠加且启用剔除时可用。百分位和广义极端学生化偏差的范围为 0–1，具体含义取决于算法；其他阈值不能为负。"},
            "maps": {"name": "输出剔除图", "tooltip": "选择是否生成用于检查被剔除像素的图像。\n\n无：不生成剔除图。\n合并：将低值与高值剔除结果合并为一张图。\n分离：分别生成低值和高值剔除图。\n\n仅平均叠加且启用剔除时可用；低、高阈值不能同时为 0。"},
            "normalization": {"name": "输入归一化", "tooltip": "选择叠加前如何归一化输入帧。\n\n默认：不传入归一化选项；Siril 1.4.5 实际初始化为不归一化。\n无：不进行归一化。\n加法：校正背景偏移。\n乘法：校正乘法比例差异。\n加法与缩放：加法归一化并调整尺度。\n乘法与缩放：乘法归一化并调整尺度。\n\n仅中位数或平均叠加可用。快速归一化、RGB 背景均衡及噪声权重需要明确选择归一化方法。"},
            "fastnorm": {"name": "快速归一化", "tooltip": "控制是否使用较快的归一化估计方法。\n\n开启：处理大量帧时可能节省时间，但结果可能与默认估计方法不同。\n关闭：使用默认估计方法。\n\n仅中位数或平均叠加且明确选择归一化方法时可用。"},
            "weight": {"name": "图像权重", "tooltip": "选择平均叠加时各帧的贡献权重。\n\n无：不应用权重。\n噪声：背景噪声较低的帧权重更大。\n星点数：使用配准时测得的星点数。\n加权半高全宽：使用配准时测得的加权半高全宽。\n\n仅平均叠加可用。星点数和加权半高全宽需要配准数据；噪声权重需要明确选择归一化方法，且不能与重叠区域归一化同时使用。"},
            "feather": {"name": "边缘羽化（像素）", "tooltip": "控制图像边缘羽化的宽度，单位为像素。\n\n帧边界明显时可尝试增大；边缘贡献减少过多时可尝试减小。数值越大，受影响的边缘区域越宽；越小则越窄。\n\n0 表示关闭羽化。仅平均叠加可用。"},
            "rgb_equal": {"name": "RGB 背景均衡", "tooltip": "控制归一化时是否均衡彩色图像的背景通道。\n\n开启：背景存在偏色且后续不做颜色校准时可考虑使用；背景颜色可能改变。\n关闭：不进行 RGB 背景均衡。\n\n仅中位数或平均叠加且明确选择归一化方法时可用。"},
            "maximize": {"name": "扩展画布", "tooltip": "控制输出画布是否覆盖所有已配准帧。\n\n开启：各帧有位移时保留全部覆盖范围；边缘可能只有较少帧参与。\n关闭：不为保留全部帧的覆盖范围扩展画布。\n\n需要配准数据，中位数叠加不可用。"},
            "overlap": {"name": "重叠区域归一化", "tooltip": "控制是否使用图像的重叠区域计算归一化系数。\n\n开启：使用重叠区域计算。\n关闭：使用整幅图像计算。\n\n仅平均叠加并开启扩展画布时可用；不能与噪声权重同时使用。"},
            "upscale": {"name": "2 倍放大", "tooltip": "控制是否使用配准数据将图像尺寸放大两倍。\n\n开启：生成更大的图像，增加存储消耗，但不保证新增细节。\n关闭：保持正常输出比例。\n\n需要配准数据；中位数叠加和已进行 Drizzle 的输入不可用。"},
            "output_norm": {"name": "输出归一化", "tooltip": "控制是否将叠加结果重新缩放到 0–1。\n\n开启：将输出数值缩放至 0–1。\n关闭：不执行输出归一化。\n\n仅中位数或平均叠加可用。"},
            "bits32": {"name": "32 位输出", "tooltip": "控制是否以 32 位浮点格式保存输出。\n\n开启：覆盖 Siril 位深设置，保存为 32 位浮点数；适合后续处理，文件通常更大。\n关闭：使用 Siril 已配置的位深。"},
        },
        "outputs": {
            "0": {"name": "叠加结果 · 文件路径", "tooltip": "叠加结果图像的文件路径。"},
            "1": {"name": "合并剔除图 · 文件路径", "tooltip": "选择输出合并剔除图时生成的文件路径。"},
            "2": {"name": "低值剔除图 · 文件路径", "tooltip": "选择输出分离剔除图时生成的低值剔除图路径。"},
            "3": {"name": "高值剔除图 · 文件路径", "tooltip": "选择输出分离剔除图时生成的高值剔除图路径。"},
        },
    },
    load_node,
)
