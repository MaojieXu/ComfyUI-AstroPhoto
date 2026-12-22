"""Adjust contrast around an absolute pivot value."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, NumberField, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels, require_debayered

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

CONTRAST = Parameter.float(
    "contrast",
    label=Text("Contrast", "对比度"),
    default=1.0,
    min=0.0,
    max=3.0,
    step=0.05,
    description=Text("Scale separation from the pivot value.", "以支点值为中心缩放像素间距。"),
)
PIVOT = Parameter.float(
    "pivot",
    label=Text("Pivot", "支点"),
    default=0.5,
    step=0.01,
    description=Text("Absolute pixel value that stays unchanged.", "调整对比度时保持不变的绝对像素值。"),
)


def process(pixels: Pixels, contrast: float = 1.0, pivot: float = 0.5) -> Pixels:
    return np.asarray((pixels - pivot) * contrast + pivot, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[CONTRAST], ctx[PIVOT])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoContrastV2",
    title=Text("Contrast", "对比度"),
    category=Text("Color Adjustment", "调色"),
    description=Text("Adjust pixel contrast around an absolute pivot.", "以绝对支点调整像素对比度。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(CONTRAST, PIVOT),
    components=(Slider(CONTRAST), NumberField(PIVOT), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
