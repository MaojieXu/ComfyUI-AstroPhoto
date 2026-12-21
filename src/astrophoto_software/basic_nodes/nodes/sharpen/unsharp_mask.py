"""Unsharp mask for FITS images."""

from importlib import import_module

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

RADIUS = Parameter.float(
    "radius",
    label=Text("Radius", "半径"),
    default=2.0,
    min=0.1,
    max=10.0,
    step=0.1,
    description=Text("Larger values affect broader structures.", "增大将影响更大结构。"),
)
AMOUNT = Parameter.float(
    "amount",
    label=Text("Amount", "强度"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.05,
    description=Text("Reduce when stars show halos.", "星点出现光晕时降低。"),
)
THRESHOLD = Parameter.float(
    "threshold",
    label=Text("Threshold", "阈值"),
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.001,
    description=Text("Raise to avoid sharpening noise.", "增大以减少噪声增强。"),
)


def process(
    pixels: Pixels,
    scale: float,
    radius: float,
    amount: float,
    threshold: float,
) -> Pixels:
    gaussian_filter = import_module("scipy.ndimage").gaussian_filter
    blurred = np.asarray(gaussian_filter(pixels, radius * scale, axes=(-2, -1)), dtype=np.float32)
    delta = pixels - blurred
    result = pixels + np.where(np.abs(delta) > threshold, amount * delta, 0)
    return np.asarray(result, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    filled, missing = ctx.env.fill_missing(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(
        filled,
        min(geometry.scale_x, geometry.scale_y),
        ctx[RADIUS],
        ctx[AMOUNT],
        ctx[THRESHOLD],
    )
    result[missing] = np.nan
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoUnsharpMask",
    title=Text("Unsharp Mask", "反锐化掩模"),
    category=Text("Sharpen", "锐化"),
    description=Text("Unsharp Mask on FITS data.", "反锐化掩模"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(RADIUS, AMOUNT, THRESHOLD),
    components=(Slider(RADIUS), Slider(AMOUNT), Slider(THRESHOLD), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
