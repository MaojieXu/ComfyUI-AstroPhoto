"""Subtract each channel's mean over a selected reference region."""

import numpy as np

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    RectSelector,
    Text,
)

from astrophoto.node_sdk.fits import matrix_rect

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "输入"))
BACKGROUND_REFERENCE = Parameter.rect(
    "background_reference",
    label=Text("Background Reference", "参考区域"),
    relative_to=IMAGE,
    description=Text("Region used to measure each channel's mean level.", "用于测量各通道平均水平的参考区域。"),
)
RESULT = Output.image("result", label=Text("Result", "结果"))
VIEW = Preview(IMAGE, RESULT, default=IMAGE)


def process(pixels: Pixels, area: tuple[int, int, int, int] | None) -> Pixels:
    selected = pixels if area is None else pixels[..., area[1] : area[1] + area[3], area[0] : area[0] + area[2]]
    if selected.shape[-2:] != pixels.shape[-2:] and min(selected.shape[-2:]) == 0:
        raise ValueError(f"Background reference {area} selects no pixels")
    mean = selected.mean(axis=(-2, -1), keepdims=True, dtype=np.float64)
    return np.asarray(pixels - mean, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    selection = matrix_rect(ctx[BACKGROUND_REFERENCE], pixels.shape[-2], header)
    result = process(pixels, selection)
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoSubtractRegionMean",
    title=Text("Subtract Region Mean", "减去区域均值"),
    category=Text("Background", "背景处理"),
    description=Text(
        "Subtract the mean of the reference region from each channel.",
        "从每个通道减去该通道参考区域的均值。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(BACKGROUND_REFERENCE,),
    components=(VIEW, RectSelector(VIEW, BACKGROUND_REFERENCE)),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
