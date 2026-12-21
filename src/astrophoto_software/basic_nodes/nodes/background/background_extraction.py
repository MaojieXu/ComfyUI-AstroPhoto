"""Fit and remove smooth per-channel sky models from FITS images."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    RegionsSelector,
    Select,
    Slider,
    Text,
    Toggle,
)
from astrophoto.node_sdk.context import RegionReport

from ...environment import Pixels
from .region_sampling import (
    AUTO_CONTROL,
    AUTO_FILTER,
    EXTRA_COMPONENTS,
    EXTRA_PARAMETERS,
    REGION_INDICATORS,
    REGION_OVERRIDES,
    measure,
    sampling_components,
    sampling_parameters,
)

IMAGE = Input.image("image", label=Text("Image", "图像"))
SAMPLE_REGIONS = Parameter.regions(
    "sample_regions",
    label=Text("Sample Regions", "采样区域"),
    relative_to=IMAGE,
    description=Text(
        "Background sampling boxes; unset uses the automatic grid.",
        "背景采样框；未设置时使用自动网格。",
    ),
)
GRID_SIZE = Parameter.integer(
    "grid_size",
    label=Text("Grid Size", "网格密度"),
    default=12,
    min=3,
    max=48,
    step=1,
    description=Text("Samples per axis when no regions are selected.", "未选区域时每轴取样数量。"),
)
CORRECTION = Parameter.choice(
    "correction",
    label=Text("Correction", "校正方式"),
    default="subtract",
    options=("subtract", "division"),
    description=Text(
        "Subtract the sky model or divide by its median-normalized gradient.",
        "减去背景模型，或除以按中值归一化的梯度模型。",
    ),
)
DEGREE = Parameter.integer(
    "degree",
    label=Text("Degree", "阶数"),
    default=2,
    min=1,
    max=3,
    step=1,
    description=Text("Lower to avoid fitting nebulosity.", "降低以避免拟合星云。"),
)
REJECTION_SIGMA = Parameter.float(
    "rejection_sigma",
    label=Text("Rejection Sigma", "剔除阈值"),
    default=2.5,
    min=1.0,
    max=8.0,
    step=0.1,
    description=Text("Lower to reject more outlier regions.", "降低以排除更多离群区域。"),
)
REJECTION_ITERATIONS = Parameter.integer(
    "rejection_iterations",
    label=Text("Rejection Iterations", "剔除迭代数"),
    default=3,
    min=0,
    max=10,
    step=1,
    description=Text("Limit repeated region-fit rejection passes.", "控制区域拟合残差的重复剔除次数。"),
)
STRENGTH = Parameter.float(
    "strength",
    label=Text("Strength", "扣除强度"),
    default=1.0,
    min=0.0,
    max=1.0,
    step=0.05,
    description=Text("Reduce if faint structures disappear.", "暗部结构消失时降低。"),
)
PRESERVE_BACKGROUND = Parameter.boolean(
    "preserve_background",
    label=Text("Preserve Background", "保留背景亮度"),
    default=True,
    description=Text(
        "Keep the median sky level of each channel when subtracting the gradient.",
        "减法扣除背景梯度时，保留各通道背景模型的中值。",
    ),
)
OFFSET = Parameter.float(
    "offset",
    label=Text("Output Offset", "输出偏移"),
    default=0.0,
    step=0.01,
    description=Text("Add this value to the corrected result.", "在校正结果上加上该偏移量。"),
)
MODEL_CHANNEL_MODE = Parameter.choice(
    "model_channel_mode",
    label=Text("Model channel mode", "模型残差通道"),
    default="linked",
    options=("linked", "independent"),
    description=Text(
        "Reject model-fitting residuals with a shared region mask, or independently per channel.",
        "模型拟合残差按区域共用掩码排异，或按通道独立排异。",
    ),
)
MODEL_REJECTION = Parameter.boolean(
    "model_rejection",
    label=Text("Model rejection", "模型残差排异"),
    default=True,
    description=Text(
        "Reject sampling regions whose polynomial-fit residual exceeds the threshold.",
        "排除多项式拟合残差超过阈值的采样区域。",
    ),
)
RESULT = Output.image("result", label=Text("Result", "结果"))
BACKGROUND = Output.image("background", label=Text("Background", "背景模型"))
VIEW = Preview(IMAGE, RESULT, BACKGROUND, default=IMAGE)


def _normalized(values: NDArray[np.float64], length: int) -> NDArray[np.float64]:
    if length <= 1:
        return np.zeros_like(values)
    return 2.0 * values / (length - 1) - 1.0


def _axis(length: int) -> NDArray[np.float64]:
    if length <= 1:
        return np.zeros(1, dtype=np.float64)
    return np.linspace(-1.0, 1.0, length, dtype=np.float64)


@dataclass(frozen=True)
class _FitOutcome:
    background: Pixels
    accepted: NDArray[np.bool_]
    residual_sigma: NDArray[np.float64]
    limited: NDArray[np.bool_]


def _fit_background(
    image: Pixels,
    centers: NDArray[np.float64],
    levels: NDArray[np.float64],
    degree: int,
    rejection_sigma: float,
    rejection_iterations: int = 3,
    model_channel_mode: str = "linked",
    model_rejection: bool = True,
) -> _FitOutcome:
    if degree < 1:
        raise ValueError("Background Extraction degree must be at least 1")
    if isinstance(rejection_iterations, bool) or not isinstance(rejection_iterations, int) or rejection_iterations < 0:
        raise ValueError("Background Extraction rejection iterations must be non-negative")
    if model_channel_mode not in ("linked", "independent"):
        raise ValueError(f"Unknown model channel mode: {model_channel_mode}")
    if not isinstance(model_rejection, bool):
        raise ValueError("Background Extraction model rejection must be a boolean")
    height, width = image.shape[-2:]
    channels = 1 if image.ndim == 2 else image.shape[0]
    if channels < 1:
        raise ValueError("Background Extraction requires at least one channel")
    sample_centers = np.asarray(centers, dtype=np.float64).reshape(-1, 2)
    sample_levels = np.asarray(levels, dtype=np.float64)
    if sample_levels.ndim == 1:
        sample_levels = sample_levels.reshape(-1, 1)
    if sample_levels.shape != (len(sample_centers), channels):
        raise ValueError("Background Extraction measurements do not match image channels")

    x = _normalized(sample_centers[:, 0], width)
    y = _normalized(sample_centers[:, 1], height)
    powers = [(i, j) for i in range(degree + 1) for j in range(degree + 1 - i)]
    design = np.column_stack([x**i * y**j for i, j in powers])
    # Solve all linked channels with one design matrix. Independent fits use
    # the same loop, with one column per group.
    group = channels if model_rejection and model_channel_mode == "linked" else 1
    coefficients = np.empty((channels, len(powers)), dtype=np.float64)
    accepted = np.isfinite(sample_levels)
    limited = np.zeros(len(sample_levels), dtype=np.bool_)
    residual_sigma = np.full_like(sample_levels, np.nan)
    for start in range(0, channels, group):
        columns = slice(start, start + group)
        values = sample_levels[:, columns]
        candidate = accepted[:, columns].all(axis=1)
        passes = rejection_iterations if model_rejection else 0
        for iteration in range(passes + 1):
            solution, _, rank, _ = np.linalg.lstsq(design[candidate], values[candidate], rcond=None)
            if rank < len(powers):
                if iteration == 0:
                    raise ValueError(f"Background Extraction degree {degree} needs {len(powers)} independent samples, got rank {rank}")
                limited |= accepted[:, start] & ~candidate
                break
            # Commit the coefficients, mask and diagnostics together only on success.
            coefficients[columns] = solution.T
            accepted[:, columns] = candidate[:, None]
            residual = values - design @ solution
            error = np.abs(residual - np.median(residual[candidate], axis=0))
            scale = 1.4826 * np.median(error[candidate], axis=0)
            floor = np.finfo(np.float32).eps * np.max(np.abs(values[candidate]), axis=0)
            scores = residual_sigma[:, columns]
            scores.fill(np.nan)
            # An exact plane with one bright sample can have zero MAD.
            np.maximum(scale, floor, out=scale)
            np.divide(error, scale, out=scores, where=scale > 0)
            if iteration == passes:
                break
            keep = candidate & ~np.any(scores > rejection_sigma, axis=1)
            if np.array_equal(candidate, keep):
                break
            candidate = keep

    grid_x = _axis(width)
    grid_y = _axis(height)
    background = np.empty_like(image)
    planes = (background,) if image.ndim == 2 else tuple(background[channel] for channel in range(channels))
    for channel, plane in enumerate(planes):
        matrix = np.zeros((degree + 1, degree + 1), dtype=np.float64)
        for term, value in zip(powers, coefficients[channel], strict=True):
            matrix[term] = value
        plane[...] = np.polynomial.polynomial.polygrid2d(grid_y, grid_x, matrix.T)
    return _FitOutcome(background, accepted, residual_sigma, limited)


def fit_background(
    image: Pixels,
    centers: NDArray[np.float64],
    levels: NDArray[np.float64],
    degree: int,
    rejection_sigma: float,
    rejection_iterations: int = 3,
    model_channel_mode: str = "linked",
    model_rejection: bool = True,
) -> Pixels:
    """Fit per-channel polynomial sky models to measured region centers."""
    return _fit_background(
        image,
        centers,
        levels,
        degree,
        rejection_sigma,
        rejection_iterations,
        model_channel_mode,
        model_rejection,
    ).background


def _update_region_reports(
    reports: list[RegionReport],
    outcome: _FitOutcome,
    model_channel_mode: str,
) -> None:
    if len(reports) != len(outcome.accepted):
        raise RuntimeError("Background fit report mapping does not match measured regions")
    for row, report in enumerate(reports):
        original = report["accepted"]
        fitted = outcome.accepted[row]
        accepted = [bool(original[channel] and fitted[channel]) for channel in range(len(original))]
        report["accepted"] = accepted
        report["residual_sigma"] = [
            float(value) if np.isfinite(value) else None for value in outcome.residual_sigma[row]
        ]
        if outcome.limited[row]:
            report["reason"] = "fit_limit"
        elif accepted != original and report["reason"] == "accepted":
            report["reason"] = "linked_model_rejection" if model_channel_mode == "linked" and len(original) > 1 else "model_rejection"


def correct_background(
    image: Pixels,
    background: Pixels,
    strength: float = 1.0,
    preserve_background: bool = True,
    correction: str = "subtract",
    offset: float = 0.0,
) -> Pixels:
    """Apply the fitted sky model with subtraction or median-normalized division."""
    if correction not in ("subtract", "division"):
        raise ValueError(f"Unknown Background Extraction correction: {correction}")
    corrected = np.empty_like(image, dtype=np.float32)
    shape = (-1, *image.shape[-2:])
    for source, model, result in zip(image.reshape(shape), background.reshape(shape), corrected.reshape(shape), strict=True):
        if correction == "division":
            peak = np.max(model)
            if not np.isfinite(peak) or np.min(model) <= np.finfo(np.float32).eps * peak:
                raise ValueError("Background division requires a finite positive background model")
            np.divide(np.median(model), model, out=result)
            result *= strength
            result += 1.0 - strength
            result *= source
        else:
            np.subtract(model, np.median(model) if preserve_background else 0.0, out=result)
            result *= strength
            np.subtract(source, result, out=result)
        result += offset
    return corrected


def extract(
    image: Pixels,
    centers: NDArray[np.float64],
    levels: NDArray[np.float64],
    degree: int,
    rejection_sigma: float,
    strength: float,
    preserve_background: bool = True,
    correction: str = "subtract",
    rejection_iterations: int = 3,
    offset: float = 0.0,
    model_channel_mode: str = "linked",
    model_rejection: bool = True,
) -> tuple[Pixels, Pixels]:
    """Fit and apply a smooth per-channel sky model from region measurements."""
    background = fit_background(
        image,
        centers,
        levels,
        degree,
        rejection_sigma,
        rejection_iterations,
        model_channel_mode,
        model_rejection,
    )
    corrected = correct_background(image, background, strength, preserve_background, correction, offset)
    return corrected, background


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    centers, levels = measure(ctx, IMAGE, SAMPLE_REGIONS, pixels, header, ctx[GRID_SIZE])
    reports = [report for report in ctx.region_report if any(report["accepted"])]
    outcome = _fit_background(
        pixels,
        centers,
        levels,
        ctx[DEGREE],
        ctx[REJECTION_SIGMA],
        ctx[REJECTION_ITERATIONS],
        ctx[MODEL_CHANNEL_MODE],
        ctx[AUTO_FILTER] and ctx[MODEL_REJECTION],
    )
    _update_region_reports(reports, outcome, ctx[MODEL_CHANNEL_MODE])
    corrected = correct_background(
        pixels,
        outcome.background,
        ctx[STRENGTH],
        ctx[PRESERVE_BACKGROUND],
        ctx[CORRECTION],
        ctx[OFFSET],
    )
    ctx.checkpoint()
    ctx.env.save(corrected, header.copy(), ctx.output_path(RESULT))
    ctx.env.save(outcome.background, header.copy(), ctx.output_path(BACKGROUND))


NODE = NodeDefinition(
    node_id="AstroPhotoBackgroundExtraction",
    title=Text("Background Extraction", "背景提取"),
    category=Text("Background", "背景处理"),
    description=Text(
        "Fit and remove per-channel polynomial sky models from sampled regions.",
        "从采样区域拟合并移除各通道多项式背景模型。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT, BACKGROUND),
    parameters=(
        SAMPLE_REGIONS,
        GRID_SIZE,
        *sampling_parameters,
        CORRECTION,
        DEGREE,
        REJECTION_SIGMA,
        REJECTION_ITERATIONS,
        STRENGTH,
        PRESERVE_BACKGROUND,
        OFFSET,
        *EXTRA_PARAMETERS,
        MODEL_CHANNEL_MODE,
        MODEL_REJECTION,
        AUTO_FILTER,
    ),
    components=(
        VIEW,
        RegionsSelector(
            VIEW, SAMPLE_REGIONS, grid=GRID_SIZE, overrides=REGION_OVERRIDES,
            auto_filter=AUTO_FILTER, indicators=(*REGION_INDICATORS, MODEL_CHANNEL_MODE),
        ),
        Slider(GRID_SIZE),
        *sampling_components,
        Select(CORRECTION, labels=(Text("Subtract", "减法"), Text("Divide", "除法")), segmented=True),
        Slider(DEGREE),
        Slider(REJECTION_SIGMA),
        Slider(REJECTION_ITERATIONS, advanced=True, group=Text("Model fitting", "模型拟合")),
        Slider(STRENGTH),
        Toggle(PRESERVE_BACKGROUND, visible_when=(CORRECTION, ("subtract",))),
        NumberField(OFFSET, advanced=True),
        *EXTRA_COMPONENTS,
        Select(MODEL_CHANNEL_MODE, advanced=True, group=Text("Model fitting", "模型拟合"), labels=(Text("Linked", "联动"), Text("Independent", "独立")), segmented=True),
        Toggle(MODEL_REJECTION, advanced=True, group=Text("Model fitting", "模型拟合")),
        AUTO_CONTROL,
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
