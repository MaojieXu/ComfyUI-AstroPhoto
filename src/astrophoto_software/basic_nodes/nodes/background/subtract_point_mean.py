"""Subtract each channel's mean at selected sample points."""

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
    Text,
)

from astrophoto.node_sdk.fits import matrix_points

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "输入"))
SAMPLE_POINTS = Parameter.points(
    "sample_points",
    label=Text("Sample Points", "采样点"),
    relative_to=IMAGE,
    description=Text("Sample locations used to measure each channel level.", "用于测量各通道水平的采样位置。"),
)
RESULT = Output.image("result", label=Text("Result", "结果"))
VIEW = Preview(IMAGE, RESULT, default=IMAGE)


def process(pixels: Pixels, points: tuple[tuple[int, int], ...] | None) -> Pixels:
    if not points:
        raise ValueError("Point mean requires at least one sample point")
    xs, ys = zip(*points, strict=True)
    samples = np.asarray(pixels[..., ys, xs], dtype=np.float64)
    mean = samples.mean(axis=-1)[..., None, None]
    return np.asarray(pixels - mean, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    selection = matrix_points(ctx[SAMPLE_POINTS], pixels.shape[-2], header)
    result = process(pixels, selection)
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoSubtractPointMean",
    title=Text("Subtract Point Mean", "减去采样点均值"),
    category=Text("Background", "背景处理"),
    description=Text(
        "Subtract the mean of the selected points from each channel.",
        "从每个通道减去该通道所选采样点的均值。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SAMPLE_POINTS,),
    components=(VIEW, PointsSelector(VIEW, SAMPLE_POINTS)),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
