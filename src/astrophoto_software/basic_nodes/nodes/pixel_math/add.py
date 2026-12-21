"""Add two equally shaped FITS images without broadcasting."""

import numpy as np

from astrophoto.node_sdk import Input, NodeContext, NodeDefinition, Output, Preview, Text

from ...environment import Pixels

LEFT = Input.image("left", label=Text("Left", "左图"))
RIGHT = Input.image("right", label=Text("Right", "右图"))
RESULT = Output.image("result", label=Text("Result", "结果"))


def process(left: Pixels, right: Pixels) -> Pixels:
    if left.shape != right.shape:
        raise ValueError(f"Add requires matching image shapes, got {left.shape} and {right.shape}")
    return np.asarray(left + right, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    if ctx.geometry[LEFT].original_size != ctx.geometry[RIGHT].original_size:
        raise ValueError("Add requires matching original image dimensions")
    left, header = ctx.env.load(ctx[LEFT])
    right, _ = ctx.env.load(ctx[RIGHT])
    ctx.env.save(process(left, right), header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoAdd",
    title=Text("Add", "图像相加"),
    category=Text("Pixel Math", "像素运算"),
    description=Text("Add two FITS images with matching dimensions.", "将两张尺寸相同的 FITS 图像逐像素相加。"),
    inputs=(LEFT, RIGHT),
    outputs=(RESULT,),
    components=(Preview(LEFT, RIGHT, RESULT, default=RESULT),),
    backend=execute,
)
