"""Multiply FITS pixel values without clipping."""

import numpy as np

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Slider,
    Text,
)

from ... import normalization
from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"))

FACTOR = Parameter.float(
    "factor",
    label=Text("Factor", "乘法系数"),
    default=2.0,
    min=0.0,
    max=10.0,
    step=0.1,
    description=Text("Scale each pixel value by this factor.", "设置像素值的缩放系数。"),
)
OFFSET = Parameter.float(
    "offset",
    label=Text("Offset", "偏移"),
    default=0.0,
    step=0.01,
    description=Text("Add this value after scaling.", "缩放后加上该偏移。"),
)


def process(pixels: Pixels, factor: float, offset: float = 0.0) -> Pixels:
    result = np.asarray(np.multiply(pixels, factor), dtype=np.float32)
    if offset != 0.0:
        result += offset
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    normalization.image_range(ctx, IMAGE, pixels)
    result = process(pixels, ctx[FACTOR], offset=ctx[OFFSET])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMultiplyPixels",
    title=Text("Multiply Pixels", "像素乘法"),
    category=Text("Pixel Math", "像素运算"),
    description=Text("Apply Multiply Pixels to FITS pixels.", "对 FITS 图像进行像素乘法。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(FACTOR, OFFSET),
    components=(
        Slider(FACTOR),
        NumberField(OFFSET, advanced=True),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
