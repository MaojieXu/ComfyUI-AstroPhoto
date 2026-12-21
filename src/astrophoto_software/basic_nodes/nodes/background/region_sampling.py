"""Sample display-coordinate windows on the best available linear FITS grid."""

from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io.fits.header import Header  # type: ignore[import-untyped]
from numpy.typing import NDArray

from astrophoto.node_sdk import Input, NodeContext, Parameter, Region, Regions, Select, Slider, Text, Toggle
from astrophoto.node_sdk.context import RegionReport
from astrophoto.node_sdk.fits import first_image, matrix_rect
from astrophoto.node_sdk.samples import working_scale

from ...environment import Pixels, open_fits
from .samples import measure_region_details

AUTO_FILTER = Parameter.boolean(
    "auto_filter",
    label=Text("Automatic filtering", "自动过滤"),
    default=False,
    description=Text(
        "Reject entire regions automatically. When off, use enabled samples with valid pixels.",
        "按质量和适用的模型规则过滤采样框。关闭时使用有有效像素的已启用区域，框内排异独立生效。",
    ),
)
AUTO_CONTROL = Toggle(AUTO_FILTER, advanced=True)
STATISTIC = Parameter.choice(
    "sample_statistic",
    label=Text("Sample statistic", "采样统计"),
    default="median",
    options=("median", "mean"),
    description=Text("Compute the median or mean of retained pixels in each box.", "在各框内对保留的像素求中位数或均值。"),
)
METHOD = Parameter.choice(
    "pixel_method",
    label=Text("Pixel rejection", "框内排异"),
    default="mad",
    options=("mad", "sigma", "percentile", "none"),
    description=Text(
        "Reject outliers with MAD, sigma or percentile limits. Choose linked or independent masks.",
        "使用 MAD、标准差或百分位剔除异常像素。可联动或独立处理各通道。",
    ),
)
LOW = Parameter.float(
    "sigma_low",
    label=Text("Lower σ / %", "低阈值 σ / %"),
    default=3.0,
    min=0.1,
    max=10.0,
    step=0.1,
    description=Text("Lower limit in sigma units or bottom percentage to discard.", "低端剔除倍数，百分位模式下为低端剔除百分比。"),
)
HIGH = Parameter.float(
    "sigma_high",
    label=Text("Upper σ / %", "高阈值 σ / %"),
    default=2.5,
    min=0.1,
    max=10.0,
    step=0.1,
    description=Text("Upper limit in sigma units or top percentage to discard.", "高端剔除倍数，百分位模式下为高端剔除百分比。"),
)
ITERATIONS = Parameter.integer(
    "pixel_iterations",
    label=Text("Pixel iterations", "框内迭代次数"),
    default=3,
    min=0,
    max=10,
    description=Text("Number of MAD or sigma passes. Zero disables clipping.", "MAD 或标准差的排异次数，零次表示不剔除。"),
)
MINIMUM = Parameter.float(
    "min_fraction",
    label=Text("Minimum valid fraction", "最低有效像素比例"),
    default=0.5,
    min=0.0,
    max=1.0,
    step=0.05,
    description=Text("Exclude boxes with fewer usable pixels than this fraction.", "低于此有效像素比例的区域不参与计算。"),
)
sampling_parameters = (STATISTIC, METHOD, LOW, HIGH, ITERATIONS, MINIMUM)
sampling_components = (
    Select(STATISTIC, labels=(Text("Median", "中位数"), Text("Mean", "均值")), segmented=True),
    Select(METHOD, labels=(Text("MAD", "MAD"), Text("Sigma", "标准差"), Text("Percentile", "百分位"), Text("None", "无"))),
    Slider(LOW, advanced=True, group=Text("Pixel rejection", "像素排异")),
    Slider(HIGH, advanced=True, group=Text("Pixel rejection", "像素排异")),
    Slider(ITERATIONS, advanced=True, group=Text("Pixel rejection", "像素排异")),
    Slider(MINIMUM, advanced=True, group=Text("Region rejection", "整框排异")),
)
PIXEL_CHANNEL_MODE = Parameter.choice(
    "pixel_channel_mode",
    label=Text("Pixel channel mode", "像素排异通道"),
    default="linked",
    options=("linked", "independent"),
    description=Text(
        "Use a shared pixel mask across channels, or reject pixels independently per channel.",
        "各通道共用像素掩码，或按通道独立排异像素。",
    ),
)
QUALITY_CHANNEL_MODE = Parameter.choice(
    "quality_channel_mode",
    label=Text("Quality channel mode", "整框质量通道"),
    default="linked",
    options=("linked", "independent"),
    description=Text(
        "Apply valid-fraction and dispersion checks to the whole box, or per channel.",
        "有效率与离散度检查作用于整框，或按通道独立判断。",
    ),
)
DISPERSION_REJECTION = Parameter.boolean(
    "dispersion_rejection",
    label=Text("Dispersion rejection", "离散度排异"),
    default=False,
    description=Text(
        "Reject boxes whose dispersion exceeds the robust threshold across boxes.",
        "排除离散度超过跨框稳健阈值的采样框。",
    ),
)
DISPERSION_SIGMA = Parameter.float(
    "dispersion_sigma",
    label=Text("Dispersion sigma", "离散度阈值"),
    default=3.0,
    min=0.1,
    max=10.0,
    step=0.1,
    description=Text(
        "Robust dispersion multiple above the channel median.",
        "超过通道中位离散度的稳健倍数阈值。",
    ),
)
REGION_OVERRIDES = (("method", METHOD), ("sigma_low", LOW), ("sigma_high", HIGH), ("iterations", ITERATIONS))
REGION_INDICATORS = (PIXEL_CHANNEL_MODE, QUALITY_CHANNEL_MODE)
EXTRA_PARAMETERS = (PIXEL_CHANNEL_MODE, QUALITY_CHANNEL_MODE, DISPERSION_REJECTION, DISPERSION_SIGMA)
EXTRA_COMPONENTS = (
    Select(PIXEL_CHANNEL_MODE, advanced=True, group=Text("Pixel rejection", "像素排异"), labels=(Text("Linked", "联动"), Text("Independent", "独立")), segmented=True),
    Select(QUALITY_CHANNEL_MODE, advanced=True, group=Text("Region rejection", "整框排异"), labels=(Text("Linked", "联动"), Text("Independent", "独立")), segmented=True),
    Toggle(DISPERSION_REJECTION, advanced=True, group=Text("Region rejection", "整框排异")),
    Slider(DISPERSION_SIGMA, advanced=True, group=Text("Region rejection", "整框排异"), visible_when=(DISPERSION_REJECTION, (True,))),
)


def _axis(length: int, count: int) -> list[tuple[int, int]]:
    n = min(length, count)
    side = min(32, length // n)
    steps = max(1, n - 1)
    return [((2 * i * (length - side) + steps) // (2 * steps), side) for i in range(n)]


def grid(width: int, height: int, count: int) -> Regions:
    return tuple(Region(x, y, w, h) for y, h in _axis(height, count) for x, w in _axis(width, count))


def _settings(ctx: NodeContext, region: Region) -> tuple[str, float, float, int]:
    options = region.override or {}
    if options.keys() - {"method", "sigma_low", "sigma_high", "iterations"}:
        raise ValueError("Unknown region rejection option")
    method = options.get("method", ctx[METHOD])
    low = options.get("sigma_low", ctx[LOW])
    high = options.get("sigma_high", ctx[HIGH])
    repeats = options.get("iterations", ctx[ITERATIONS])
    if not isinstance(method, str) or method not in METHOD.options:
        raise ValueError("Unknown region rejection method")
    if not isinstance(low, (float, int)) or not isinstance(high, (float, int)) or not (0.1 <= low <= 10 and 0.1 <= high <= 10):
        raise ValueError("Region thresholds must be in [0.1, 10]")
    if not isinstance(repeats, (int, float)) or not 0 <= repeats <= 10 or int(repeats) != repeats:
        raise ValueError("Region iterations must be an integer in [0, 10]")
    return method, low, high, int(repeats)


@dataclass(frozen=True)
class _MeasuredRegion:
    index: int
    center: tuple[float, float]
    total: int
    levels: NDArray[np.float64]
    dispersion: NDArray[np.float64]
    valid: NDArray[np.int64]


def _quality(
    fraction_ok: NDArray[np.bool_],
    dispersion_ok: NDArray[np.bool_],
    quality_mode: str,
) -> tuple[list[bool], str]:
    if quality_mode == "linked":
        if not bool(fraction_ok.all()):
            return [False] * len(fraction_ok), "insufficient"
        if not bool(dispersion_ok.all()):
            return [False] * len(fraction_ok), "dispersion"
        return [True] * len(fraction_ok), "accepted"
    if quality_mode != "independent":
        raise ValueError(f"Unknown quality channel mode: {quality_mode}")
    accepted = [bool(value) for value in fraction_ok & dispersion_ok]
    reasons = [
        "insufficient" if not bool(fraction_ok[channel]) else "dispersion" for channel in range(len(fraction_ok)) if not accepted[channel]
    ]
    reason = reasons[0] if reasons else "accepted"
    return accepted, reason


def measure(
    ctx: NodeContext,
    image_input: Input[Path],
    regions_param: Parameter[Regions | None],
    pixels: Pixels,
    header: Header,
    grid_size: int | None = None,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    geometry = ctx.geometry[image_input]
    width, height = geometry.current_size
    source = ctx.range_sources.get(image_input)
    regions = ctx[regions_param]
    centers: list[tuple[float, float]] = []
    levels: list[list[float]] = []
    image = np.asarray(pixels)
    channels = 1 if image.ndim == 2 else int(image.shape[0])
    if image.ndim not in (2, 3) or channels not in (1, 3):
        raise ValueError("Background sampling supports one or three channels")
    pixel_mode = ctx[PIXEL_CHANNEL_MODE]
    automatic = ctx[AUTO_FILTER]
    quality_mode = ctx[QUALITY_CHANNEL_MODE] if automatic else "independent"
    dispersion_rejection = automatic and ctx[DISPERSION_REJECTION]
    dispersion_sigma = ctx[DISPERSION_SIGMA]
    min_fraction = ctx[MINIMUM] if automatic else 0.0
    measured: list[_MeasuredRegion] = []
    reports: list[RegionReport | None] = []
    with ExitStack() as stack:
        samples: Any = pixels
        scale = None
        sw, sh = width, height
        if source is not None:
            hdu = first_image(stack.enter_context(open_fits(source, do_not_scale_image_data=True)))
            if hdu.shape[-2:] == geometry.original_size[::-1]:
                sw, sh = geometry.original_size
                header = hdu.header
                samples = hdu.section
                scale = working_scale(header)
                regions = ctx.original_regions[regions_param] if regions is not None else None
        ctx.sampling_size = (sw, sh)
        if regions is None and grid_size is not None:
            ow, oh = geometry.original_size
            regions = grid(ow, oh, grid_size)
            if (sw, sh) != (ow, oh):
                regions = tuple(Region(*geometry.map_rect((r.x, r.y, r.width, r.height))) for r in regions)
        if not regions:
            raise ValueError("Select at least one background region")
        reports = [None] * len(regions)
        for region_index, region in enumerate(regions):
            ctx.checkpoint()
            if not region.enabled:
                reports[region_index] = RegionReport(
                    index=region_index,
                    total=0,
                    valid=[0] * channels,
                    levels=[None] * channels,
                    dispersion=[None] * channels,
                    residual_sigma=[None] * channels,
                    accepted=[False] * channels,
                    reason="disabled",
                )
                continue
            box = matrix_rect((region.x, region.y, region.width, region.height), sh, header)
            assert box is not None
            x, y, w, h = box
            method, low, high, repeats = _settings(ctx, region)
            raw = samples[..., y : y + h, x : x + w]
            patch = scale.working_pixels(raw) if scale else np.asarray(raw, dtype=np.float32)
            region_levels, region_dispersion, region_valid = measure_region_details(
                patch,
                method=method,
                sigma_low=low,
                sigma_high=high,
                iterations=repeats,
                statistic=ctx[STATISTIC],
                pixel_channel_mode=pixel_mode,
            )
            measured.append(
                _MeasuredRegion(
                    index=region_index,
                    center=((x + w / 2) * width / sw - 0.5, (y + h / 2) * height / sh - 0.5),
                    total=int(w * h),
                    levels=region_levels,
                    dispersion=region_dispersion,
                    valid=region_valid,
                )
            )

    fraction_ok = np.zeros((len(measured), channels), dtype=np.bool_)
    for row, sample in enumerate(measured):
        if sample.total > 0:
            fraction_ok[row] = (sample.valid > 0) & (sample.valid / sample.total >= min_fraction)

    dispersion_ok = fraction_ok.copy()
    if dispersion_rejection and measured:
        dispersions = np.stack([sample.dispersion for sample in measured], axis=0)
        limits = np.full(channels, np.nan, dtype=np.float64)
        for channel in range(channels):
            eligible = fraction_ok[:, channel] & np.isfinite(dispersions[:, channel])
            values = dispersions[eligible, channel]
            if values.size:
                center = float(np.median(values))
                spread = 1.4826 * float(np.median(np.abs(values - center)))
                limits[channel] = center + float(dispersion_sigma) * spread
        dispersion_ok = fraction_ok & np.isfinite(dispersions) & (dispersions <= limits[None, :])

    for row, sample in enumerate(measured):
        accepted, reason = _quality(fraction_ok[row], dispersion_ok[row], quality_mode)
        recorded_levels = [float(level) if np.isfinite(level) else None for level in sample.levels]
        recorded_dispersion = [float(spread) if np.isfinite(spread) else None for spread in sample.dispersion]
        reports[sample.index] = RegionReport(
            index=sample.index,
            total=sample.total,
            valid=[int(count) for count in sample.valid],
            levels=recorded_levels,
            dispersion=recorded_dispersion,
            residual_sigma=[None] * channels,
            accepted=accepted,
            reason=reason,
        )
        if any(accepted):
            centers.append(sample.center)
            levels.append([float(sample.levels[channel]) if accepted[channel] else float("nan") for channel in range(channels)])

    ctx.region_report.extend(report for report in reports if report is not None)
    if not levels:
        raise ValueError("No usable background regions")
    return (
        np.asarray(centers, dtype=np.float64).reshape(-1, 2),
        np.asarray(levels, dtype=np.float64).reshape(-1, channels),
    )
