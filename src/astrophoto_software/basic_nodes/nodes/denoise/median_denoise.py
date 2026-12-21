"""Median denoise for FITS images."""

from importlib import import_module

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels
from ...normalization import image_range, relative_value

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
OUTLIER_THRESHOLD = Parameter.float(
    "outlier_threshold",
    label=Text("Outlier Threshold", "异常点阈值"),
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.001,
    description=Text(
        "Only replace pixels farther than this fraction of the input range from the local median. Zero replaces every differing pixel.",
        "仅替换与局部中值之差超过输入范围该比例的像素。零替换所有不同像素。",
    ),
)


def process(
    pixels: Pixels,
    scale: float,
    radius: int,
    strength: float,
    *,
    outlier_threshold: float = 0.0,
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    if not strength:
        return pixels
    median_filter = import_module("scipy.ndimage").median_filter
    filtered = np.asarray(
        median_filter(pixels, size=2 * max(1, round(radius * scale)) + 1, axes=(-2, -1)),
        dtype=np.float32,
    )
    delta = filtered - pixels
    correction = strength * delta
    if outlier_threshold:
        cutoff = relative_value(outlier_threshold, input_range, delta=True)
        correction = np.where(np.abs(delta) > cutoff, correction, 0.0)
    return np.asarray(pixels + correction, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    bounds = image_range(ctx, IMAGE, pixels)
    filled, missing = ctx.env.fill_missing(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(
        filled,
        min(geometry.scale_x, geometry.scale_y),
        ctx[RADIUS],
        ctx[STRENGTH],
        outlier_threshold=ctx[OUTLIER_THRESHOLD],
        input_range=bounds,
    )
    result[missing] = np.nan
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMedianDenoise",
    title=Text("Median Denoise", "中值降噪"),
    category=Text("Denoise", "降噪"),
    description=Text("Median Denoise on FITS data.", "中值降噪"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(RADIUS, STRENGTH, OUTLIER_THRESHOLD),
    components=(
        Slider(RADIUS),
        Slider(STRENGTH),
        Slider(OUTLIER_THRESHOLD, advanced=True),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
