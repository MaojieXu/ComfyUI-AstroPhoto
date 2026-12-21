"""Gaussian denoise for FITS images."""

from importlib import import_module

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Select, Slider, Text

from ...environment import Pixels
from ...normalization import image_range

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
BOUNDARY_MODE = Parameter.choice(
    "boundary_mode",
    label=Text("Boundary Mode", "边界模式"),
    default="reflect",
    options=("reflect", "nearest", "mirror", "wrap", "constant"),
    description=Text(
        "Control how the filter extends pixels at image boundaries.",
        "控制滤波器在图像边界处延展像素的方式。",
    ),
)
HIGHLIGHT_PROTECTION = Parameter.float(
    "highlight_protection",
    label=Text("Highlight Protection", "亮部保护"),
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.05,
    description=Text(
        "Increase to reduce filtering in brighter tones. Zero disables protection.",
        "增大可减弱较亮区域的滤波。零关闭保护。",
    ),
)


def process(
    pixels: Pixels,
    scale: float,
    sigma: float,
    strength: float,
    *,
    boundary_mode: str = "reflect",
    highlight_protection: float = 0.0,
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    if not strength:
        return pixels
    gaussian_filter = import_module("scipy.ndimage").gaussian_filter
    filtered = np.asarray(
        gaussian_filter(pixels, sigma * scale, axes=(-2, -1), mode=boundary_mode),
        dtype=np.float32,
    )
    delta = filtered - pixels
    if highlight_protection:
        low, high = input_range
        level = np.clip((pixels - low) / (high - low), 0.0, 1.0)
        delta = delta * (1.0 - highlight_protection * level)
    return np.asarray(pixels + strength * delta, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    bounds = image_range(ctx, IMAGE, pixels)
    filled, missing = ctx.env.fill_missing(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(
        filled,
        min(geometry.scale_x, geometry.scale_y),
        ctx[SIGMA],
        ctx[STRENGTH],
        boundary_mode=ctx[BOUNDARY_MODE],
        highlight_protection=ctx[HIGHLIGHT_PROTECTION],
        input_range=bounds,
    )
    result[missing] = np.nan
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoGaussianDenoise",
    title=Text("Gaussian Denoise", "高斯降噪"),
    category=Text("Denoise", "降噪"),
    description=Text("Gaussian Denoise on FITS data.", "高斯降噪"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SIGMA, STRENGTH, BOUNDARY_MODE, HIGHLIGHT_PROTECTION),
    components=(
        Slider(SIGMA),
        Slider(STRENGTH),
        Select(BOUNDARY_MODE, advanced=True, labels=(Text("Reflect", "反射"), Text("Nearest", "最近邻"), Text("Mirror", "镜像"), Text("Wrap", "循环"), Text("Constant", "常量"))),
        Slider(HIGHLIGHT_PROTECTION, advanced=True),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
