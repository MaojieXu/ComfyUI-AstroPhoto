"""Gaussian denoise for FITS images."""

from importlib import import_module

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

SIGMA = Parameter.float(
    "sigma",
    label=Text("Sigma", "半径"),
    default=1.5,
    min=0.1,
    max=10.0,
    step=0.1,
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


def process(pixels: Pixels, scale: float, sigma: float, strength: float) -> Pixels:
    if not strength:
        return pixels
    gaussian_filter = import_module("scipy.ndimage").gaussian_filter
    filtered = np.asarray(gaussian_filter(pixels, sigma * scale, axes=(-2, -1)), dtype=np.float32)
    return np.asarray(pixels + strength * (filtered - pixels), dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    filled, missing = ctx.env.fill_missing(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(filled, min(geometry.scale_x, geometry.scale_y), ctx[SIGMA], ctx[STRENGTH])
    result[missing] = np.nan
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoGaussianDenoise",
    title=Text("Gaussian Denoise", "高斯降噪"),
    category=Text("Denoise", "降噪"),
    description=Text("Gaussian Denoise on FITS data.", "高斯降噪"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SIGMA, STRENGTH),
    components=(Slider(SIGMA), Slider(STRENGTH), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
