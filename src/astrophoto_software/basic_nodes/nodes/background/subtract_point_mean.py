"""Subtract each channel's mean at selected sample points."""

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    PointsSelector,
    Preview,
    Select,
    Slider,
    Text,
)

from astrophoto.node_sdk.fits import matrix_points

from ...environment import Pixels
from .samples import subtract

IMAGE = Input.image("image", label=Text("Image", "输入"))
SAMPLE_POINTS = Parameter.points(
    "sample_points",
    label=Text("Sample Points", "采样点"),
    relative_to=IMAGE,
    description=Text("Sample locations used to measure each channel level.", "用于测量各通道水平的采样位置。"),
)
STATISTIC = Parameter.choice(
    "statistic",
    label=Text("Statistic", "统计方式"),
    default="mean",
    options=("mean", "median"),
    description=Text("Use the mean or median of the selected samples.", "使用所选采样点的均值或中位数。"),
)
STRENGTH = Parameter.float(
    "strength",
    label=Text("Strength", "扣除强度"),
    default=1.0,
    min=0.0,
    max=1.0,
    step=0.05,
    description=Text("Scale how much of the measured level is subtracted.", "缩放从图像中扣除的测量水平。"),
)
OFFSET = Parameter.float(
    "offset",
    label=Text("Offset", "偏移"),
    default=0.0,
    step=0.01,
    description=Text("Add this value to the result after subtraction.", "扣除后向结果加上该偏移量。"),
)
RESULT = Output.image("result", label=Text("Result", "结果"))
VIEW = Preview(IMAGE, RESULT, default=IMAGE)


def process(
    pixels: Pixels,
    points: tuple[tuple[int, int], ...] | None,
    statistic: str = "mean",
    strength: float = 1.0,
    offset: float = 0.0,
) -> Pixels:
    if not points:
        raise ValueError("Point mean requires at least one sample point")
    xs, ys = zip(*points, strict=True)
    return subtract(pixels, pixels[..., ys, xs], statistic, strength, offset)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    selection = matrix_points(ctx[SAMPLE_POINTS], pixels.shape[-2], header)
    result = process(
        pixels,
        selection,
        statistic=ctx[STATISTIC],
        strength=ctx[STRENGTH],
        offset=ctx[OFFSET],
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoSubtractPointMean",
    title=Text("Subtract Point Mean", "减去采样点均值"),
    category=Text("Background", "背景处理"),
    description=Text(
        "Subtract a selected point statistic from each channel.",
        "从每个通道减去所选采样点的统计值。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SAMPLE_POINTS, STATISTIC, STRENGTH, OFFSET),
    components=(
        VIEW,
        PointsSelector(VIEW, SAMPLE_POINTS),
        Select(STATISTIC, labels=(Text("Mean", "均值"), Text("Median", "中位数")), segmented=True),
        Slider(STRENGTH),
        NumberField(OFFSET, advanced=True),
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
