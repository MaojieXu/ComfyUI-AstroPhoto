"""Adjust FITS contrast around a fixed brightness pivot."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

CONTRAST = Parameter.float(
    "contrast",
    label=Text("Contrast", "对比度"),
    default=1.0,
    min=0.0,
    max=3.0,
    step=0.05,
    description=Text("Increase separation around the pivot.", "增大支点两侧亮度差。"),
)
PIVOT = Parameter.float(
    "pivot",
    label=Text("Pivot", "支点"),
    default=0.5,
    min=0.0,
    max=1.0,
    step=0.01,
    description=Text("Brightness that stays unchanged.", "保持不变的亮度。"),
)


def process(pixels: Pixels, contrast: float, pivot: float) -> Pixels:
    return np.asarray((pixels - pivot) * contrast + pivot, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, ctx[CONTRAST], ctx[PIVOT])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoContrast",
    title=Text("Contrast", "对比度"),
    category=Text("Color", "色彩处理"),
    description=Text("Contrast on FITS data.", "对比度"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(CONTRAST, PIVOT),
    components=(Slider(CONTRAST), Slider(PIVOT), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
