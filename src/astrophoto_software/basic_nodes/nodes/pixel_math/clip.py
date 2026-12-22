"""Limit pixel values to a minimum and maximum."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, NumberField, Output, Parameter, Preview, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))
MINIMUM = Parameter.float(
    "minimum",
    label=Text("Minimum", "最小值"),
    default=0.0,
    step=0.01,
    description=Text("Lower bound; smaller values become this value.", "下限；更小的值变为该值。"),
)
MAXIMUM = Parameter.float(
    "maximum",
    label=Text("Maximum", "最大值"),
    default=1.0,
    step=0.01,
    description=Text("Upper bound; larger values become this value.", "上限；更大的值变为该值。"),
)


def process(pixels: Pixels, minimum: float = 0.0, maximum: float = 1.0) -> Pixels:
    if minimum > maximum:
        raise ValueError(f"Clip minimum {minimum} must not exceed maximum {maximum}")
    return np.asarray(np.clip(pixels, minimum, maximum), dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, ctx[MINIMUM], ctx[MAXIMUM])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoClip",
    title=Text("Clip", "限幅"),
    category=Text("Channels & Math", "通道与运算"),
    description=Text("Limit pixel values between an inclusive minimum and maximum.", "将像素值限制在包含端点的上下限之间。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(MINIMUM, MAXIMUM),
    components=(NumberField(MINIMUM), NumberField(MAXIMUM), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
