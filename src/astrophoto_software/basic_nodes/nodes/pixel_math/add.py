"""Add two equally shaped FITS images without broadcasting."""

import numpy as np

from astrophoto.node_sdk import Input, NodeContext, NodeDefinition, NumberField, Output, Parameter, Preview, Slider, Text

from ... import normalization
from ...environment import Pixels

LEFT = Input.image("left", label=Text("Left", "左图"))
RIGHT = Input.image("right", label=Text("Right", "右图"))
RESULT = Output.image("result", label=Text("Result", "结果"))

LEFT_WEIGHT = Parameter.float(
    "left_weight",
    label=Text("Left Weight", "左图权重"),
    default=1.0,
    min=0.0,
    max=10.0,
    step=0.1,
    description=Text("Weight applied to the left image before summing.", "求和前应用于左图的权重。"),
)
RIGHT_WEIGHT = Parameter.float(
    "right_weight",
    label=Text("Right Weight", "右图权重"),
    default=1.0,
    min=0.0,
    max=10.0,
    step=0.1,
    description=Text("Weight applied to the right image before summing.", "求和前应用于右图的权重。"),
)
OFFSET = Parameter.float(
    "offset",
    label=Text("Offset", "偏移"),
    default=0.0,
    step=0.01,
    description=Text("Add this value after weighting both images.", "两图加权后加上该偏移。"),
)


def process(
    left: Pixels,
    right: Pixels,
    left_weight: float = 1.0,
    right_weight: float = 1.0,
    offset: float = 0.0,
) -> Pixels:
    if left.shape != right.shape:
        raise ValueError(f"Add requires matching image shapes, got {left.shape} and {right.shape}")
    if left_weight == 1.0 and right_weight == 1.0:
        result = np.asarray(np.add(left, right), dtype=np.float32)
    else:
        left_term = left if left_weight == 1.0 else np.multiply(left, left_weight)
        right_term = right if right_weight == 1.0 else np.multiply(right, right_weight)
        result = np.asarray(np.add(left_term, right_term), dtype=np.float32)
    if offset != 0.0:
        result += offset
    return result


def execute(ctx: NodeContext) -> None:
    if ctx.geometry[LEFT].original_size != ctx.geometry[RIGHT].original_size:
        raise ValueError("Add requires matching original image dimensions")
    left, header = ctx.env.load(ctx[LEFT])
    right, _ = ctx.env.load(ctx[RIGHT])
    normalization.image_range(ctx, LEFT, left)
    result = process(
        left,
        right,
        left_weight=ctx[LEFT_WEIGHT],
        right_weight=ctx[RIGHT_WEIGHT],
        offset=ctx[OFFSET],
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoAdd",
    title=Text("Add", "图像相加"),
    category=Text("Pixel Math", "像素运算"),
    description=Text("Add two FITS images with matching dimensions.", "将两张尺寸相同的 FITS 图像逐像素相加。"),
    inputs=(LEFT, RIGHT),
    outputs=(RESULT,),
    parameters=(LEFT_WEIGHT, RIGHT_WEIGHT, OFFSET),
    components=(
        Slider(LEFT_WEIGHT),
        Slider(RIGHT_WEIGHT),
        NumberField(OFFSET, advanced=True),
        Preview(LEFT, RIGHT, RESULT, default=RESULT),
    ),
    backend=execute,
)
