"""Median denoise for FITS images."""

from importlib import import_module

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

RADIUS = Parameter.integer(
    "radius",
    label=Text("Radius", "半径"),
    default=1,
    min=1,
    max=6,
    step=1,
    description=Text("Larger values affect broader structures.", "增大将影响更大结构。"),
)
STRENGTH = Parameter.float(
    "strength",
    label=Text("Strength", "强度"),
    default=0.5,
    min=0.0,
    max=1.0,
    step=0.05,
    description=Text("Zero preserves input, one fully smooths.", "零保留原图，一使用完整滤波结果。"),
)


def process(pixels: Pixels, scale: float, radius: int, strength: float) -> Pixels:
    if not strength:
        return pixels
    median_filter = import_module("scipy.ndimage").median_filter
    filtered = np.asarray(
        median_filter(pixels, size=2 * max(1, round(radius * scale)) + 1, axes=(-2, -1)),
        dtype=np.float32,
    )
    return np.asarray(pixels + strength * (filtered - pixels), dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    filled, missing = ctx.env.fill_missing(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(filled, min(geometry.scale_x, geometry.scale_y), ctx[RADIUS], ctx[STRENGTH])
    result[missing] = np.nan
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMedianDenoise",
    title=Text("Median Denoise", "中值降噪"),
    category=Text("Denoise", "降噪"),
    description=Text("Median Denoise on FITS data.", "中值降噪"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(RADIUS, STRENGTH),
    components=(Slider(RADIUS), Slider(STRENGTH), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
