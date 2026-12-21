"""Subtract each channel's mean over a selected reference region."""

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    RectSelector,
    Select,
    Slider,
    Text,
)

from astrophoto.node_sdk.fits import matrix_rect

from ...environment import Pixels
from .samples import subtract

IMAGE = Input.image("image", label=Text("Image", "输入"))
BACKGROUND_REFERENCE = Parameter.rect(
    "background_reference",
    label=Text("Background Reference", "参考区域"),
    relative_to=IMAGE,
    description=Text("Region used to measure each channel's level.", "用于测量各通道水平的参考区域。"),
)
STATISTIC = Parameter.choice(
    "statistic",
    label=Text("Statistic", "统计方式"),
    default="mean",
    options=("mean", "median"),
    description=Text("Use the mean or median of the reference region.", "使用参考区域的均值或中位数。"),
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
    area: tuple[int, int, int, int] | None,
    statistic: str = "mean",
    strength: float = 1.0,
    offset: float = 0.0,
) -> Pixels:
    selected = pixels if area is None else pixels[..., area[1] : area[1] + area[3], area[0] : area[0] + area[2]]
    if selected.shape[-2:] != pixels.shape[-2:] and min(selected.shape[-2:]) == 0:
        raise ValueError(f"Background reference {area} selects no pixels")
    return subtract(pixels, selected, statistic, strength, offset)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    selection = matrix_rect(ctx[BACKGROUND_REFERENCE], pixels.shape[-2], header)
    result = process(
        pixels,
        selection,
        statistic=ctx[STATISTIC],
        strength=ctx[STRENGTH],
        offset=ctx[OFFSET],
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoSubtractRegionMean",
    title=Text("Subtract Region Mean", "减去区域均值"),
    category=Text("Background", "背景处理"),
    description=Text(
        "Subtract a selected region statistic from each channel.",
        "从每个通道减去参考区域的统计值。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(BACKGROUND_REFERENCE, STATISTIC, STRENGTH, OFFSET),
    components=(
        VIEW,
        RectSelector(VIEW, BACKGROUND_REFERENCE),
        Select(STATISTIC, labels=(Text("Mean", "均值"), Text("Median", "中位数")), segmented=True),
        Slider(STRENGTH),
        NumberField(OFFSET, advanced=True),
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
