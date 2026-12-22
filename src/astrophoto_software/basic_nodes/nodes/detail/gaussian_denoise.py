"""Smooth FITS image detail with a Gaussian filter."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels, require_debayered, require_finite

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

SIGMA = Parameter.float(
    "sigma",
    label=Text("Sigma", "半径"),
    default=0.8,
    min=0.1,
    max=10.0,
    step=0.1,
    description=Text(
        "Gaussian smoothing radius in full-resolution pixels.",
        "全分辨率像素中的高斯平滑半径。",
    ),
)


def process(pixels: Pixels, sigma: float, scale: float = 1.0) -> Pixels:
    from scipy.ndimage import gaussian_filter  # type: ignore[import-untyped]

    filtered = gaussian_filter(pixels, sigma=sigma * scale, axes=(-2, -1))
    return np.asarray(filtered, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    require_finite(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(pixels, ctx[SIGMA], min(geometry.scale_x, geometry.scale_y))
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoGaussianDenoiseV2",
    title=Text("Gaussian Denoise", "高斯降噪"),
    category=Text("Detail", "细节处理"),
    description=Text(
        "Smooth spatial detail with a Gaussian filter.",
        "使用高斯滤波平滑空间细节。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SIGMA,),
    components=(
        Slider(SIGMA),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
