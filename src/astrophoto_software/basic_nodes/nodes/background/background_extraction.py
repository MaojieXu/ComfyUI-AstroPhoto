"""Fit and remove smooth per-channel sky models from FITS images."""

import numpy as np

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    PointsSelector,
    Preview,
    Slider,
    Text,
    Toggle,
)

from astrophoto.node_sdk.fits import matrix_points

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
GRID_SIZE = Parameter.integer(
    "grid_size",
    label=Text("Grid Size", "网格密度"),
    default=12,
    min=3,
    max=48,
    step=1,
    description=Text("Samples per axis when no points are selected.", "未选点时每轴取样数量。"),
)
SAMPLE_RADIUS = Parameter.integer(
    "sample_radius",
    label=Text("Sample Radius", "采样半径"),
    default=8,
    min=1,
    max=64,
    step=1,
    description=Text("Increase for noisy backgrounds.", "背景噪声较大时增大。"),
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
    description=Text("Lower to reject more outliers.", "降低以排除更多离群点。"),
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
        "扣除背景梯度时，保留各通道背景模型的中值。",
    ),
)
SAMPLE_POINTS = Parameter.points(
    "sample_points",
    label=Text("Sample Points", "采样点"),
    relative_to=IMAGE,
    description=Text("Empty selects automatic sampling. Avoid stars and nebulosity.", "留空自动采样，采样点应避开恒星和星云。"),
)
RESULT = Output.image("result", label=Text("Result", "结果"))
BACKGROUND = Output.image("background", label=Text("Background", "背景模型"))
VIEW = Preview(IMAGE, RESULT, BACKGROUND, default=IMAGE)


def extract(
    image: Pixels,
    scale: float,
    sample_points: tuple[tuple[int, int], ...] | None,
    grid_size: int,
    sample_radius: int,
    degree: int,
    rejection_sigma: float,
    strength: float,
    preserve_background: bool = True,
) -> tuple[Pixels, Pixels]:
    """Estimate a smooth sky in normalized pixel coordinates."""
    height, width = image.shape[-2:]
    if not sample_points:
        margin = min(round(sample_radius * scale), min(height, width) // 4)
        xs = np.unique(np.linspace(margin, width - 1 - margin, grid_size).round().astype(int))
        ys = np.unique(np.linspace(margin, height - 1 - margin, grid_size).round().astype(int))
        sample_points = tuple((int(x), int(y)) for y in ys for x in xs)
    if any(not (0 <= x < width and 0 <= y < height) for x, y in sample_points):
        raise ValueError(f"Background Extraction sample outside {width}x{height}")
    radius = min(max(1, round(sample_radius * scale)), min(height, width) // 4)
    xaxis = np.linspace(-1, 1, width)
    yaxis = np.linspace(-1, 1, height)
    powers = [(i, j) for i in range(degree + 1) for j in range(degree + 1 - i)]
    design = np.asarray([[xaxis[x] ** i * yaxis[y] ** j for i, j in powers] for x, y in sample_points], dtype=np.float64)
    background = np.empty_like(image)
    for plane, model in zip(image.reshape(-1, height, width), background.reshape(-1, height, width), strict=True):
        values = np.asarray(
            [np.nanmedian(plane[max(0, y - radius) : y + radius + 1, max(0, x - radius) : x + radius + 1]) for x, y in sample_points],
            dtype=np.float64,
        )
        valid = np.isfinite(values)
        for iteration in range(4):
            coefficients, _, rank, _ = np.linalg.lstsq(design[valid], values[valid], rcond=None)
            if rank < len(powers):
                raise ValueError(f"Background Extraction degree {degree} needs {len(powers)} independent samples, got rank {rank}")
            residual = values - design @ coefficients
            center = np.median(residual[valid])
            error = np.abs(residual - center)
            sigma = 1.4826 * np.median(error[valid])
            if iteration == 3 or sigma <= np.finfo(np.float32).eps * np.max(np.abs(values[valid])):
                break
            keep = valid & (error <= sigma * rejection_sigma)
            if np.array_equal(keep, valid) or keep.sum() < len(powers):
                break
            valid = keep
        matrix = np.zeros((degree + 1, degree + 1))
        for term, value in zip(powers, coefficients, strict=True):
            matrix[term] = value
        model[:] = np.polynomial.polynomial.polygrid2d(yaxis, xaxis, matrix.T)
    correction = background
    if preserve_background:
        correction = background - np.median(background, axis=(-2, -1), keepdims=True)
    return np.asarray(image - strength * correction, dtype=np.float32), background


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    geometry = ctx.geometry[IMAGE]
    scale = min(geometry.scale_x, geometry.scale_y)
    points = matrix_points(ctx[SAMPLE_POINTS], pixels.shape[-2], header)
    corrected, background = extract(
        pixels,
        scale,
        points,
        ctx[GRID_SIZE],
        ctx[SAMPLE_RADIUS],
        ctx[DEGREE],
        ctx[REJECTION_SIGMA],
        ctx[STRENGTH],
        ctx[PRESERVE_BACKGROUND],
    )
    ctx.checkpoint()
    ctx.env.save(corrected, header.copy(), ctx.output_path(RESULT))
    ctx.env.save(background, header.copy(), ctx.output_path(BACKGROUND))


NODE = NodeDefinition(
    node_id="AstroPhotoBackgroundExtraction",
    title=Text("Background Extraction", "背景提取"),
    category=Text("Background", "背景处理"),
    description=Text("Fit per-channel polynomial sky models from automatic or manual samples.", "背景提取"),
    inputs=(IMAGE,),
    outputs=(RESULT, BACKGROUND),
    parameters=(GRID_SIZE, SAMPLE_RADIUS, DEGREE, REJECTION_SIGMA, STRENGTH, PRESERVE_BACKGROUND, SAMPLE_POINTS),
    components=(
        Slider(GRID_SIZE),
        Slider(SAMPLE_RADIUS),
        Slider(DEGREE),
        Slider(REJECTION_SIGMA),
        Slider(STRENGTH),
        Toggle(PRESERVE_BACKGROUND),
        VIEW,
        PointsSelector(VIEW, SAMPLE_POINTS),
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
