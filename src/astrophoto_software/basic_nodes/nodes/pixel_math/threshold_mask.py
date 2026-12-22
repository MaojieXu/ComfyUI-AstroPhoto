"""Create a binary mask for monochrome pixels above a threshold."""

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
    Text,
    Toggle,
)

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"), display_range=(0.0, 1.0))
THRESHOLD = Parameter.float(
    "threshold",
    label=Text("Threshold", "阈值"),
    default=0.5,
    step=0.01,
    description=Text("Select pixels strictly greater than this value.", "选择严格大于该值的像素。"),
)
INVERT = Parameter.boolean(
    "invert",
    label=Text("Invert", "反转"),
    default=False,
    description=Text("Swap selected and unselected finite pixels.", "交换有限像素的选中与未选中状态。"),
)


def process(pixels: Pixels, threshold: float = 0.5, invert: bool = False) -> Pixels:
    pixels = np.asarray(pixels, dtype=np.float32)
    if pixels.ndim != 2:
        raise ValueError(f"Threshold Mask requires a monochrome image, received {pixels.shape}")
    missing = np.isnan(pixels)
    selected = pixels > threshold
    if invert:
        selected = ~selected & ~missing
    result = selected.astype(np.float32)
    result[missing] = np.nan
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, ctx[THRESHOLD], ctx[INVERT])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoThresholdMask",
    title=Text("Threshold Mask", "阈值掩膜"),
    category=Text("Channels & Math", "通道与运算"),
    description=Text(
        "Create a binary mask for monochrome pixels above a threshold while preserving NaN.",
        "为高于阈值的单色像素创建二值掩膜，并保留 NaN。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(THRESHOLD, INVERT),
    components=(NumberField(THRESHOLD), Toggle(INVERT), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
