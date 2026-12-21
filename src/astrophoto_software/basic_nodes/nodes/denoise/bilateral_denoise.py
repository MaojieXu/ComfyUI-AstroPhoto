"""Bilateral denoise for FITS images."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

SIGMA_COLOR = Parameter.float(
    "sigma_color",
    label=Text("Sigma Color", "色差尺度"),
    default=0.05,
    min=0.001,
    max=1.0,
    step=0.001,
    description=Text("Lower to preserve edges in normalized input.", "降低以保留归一化输入的边缘。"),
)
SIGMA_SPATIAL = Parameter.float(
    "sigma_spatial",
    label=Text("Sigma Spatial", "半径"),
    default=2.0,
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


def process(
    pixels: Pixels,
    scale: float,
    sigma_color: float,
    sigma_spatial: float,
    strength: float,
) -> Pixels:
    from skimage.restoration import denoise_bilateral

    if not strength:
        return pixels

    def smooth(plane: np.ndarray) -> Pixels:
        return np.asarray(
            denoise_bilateral(
                plane,
                sigma_color=sigma_color,
                sigma_spatial=sigma_spatial * scale,
                mode="reflect",
            ),
            dtype=np.float32,
        )

    filtered = smooth(pixels) if pixels.ndim == 2 else np.stack([smooth(channel) for channel in pixels])
    return np.asarray(pixels + strength * (filtered - pixels), dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    filled, missing = ctx.env.fill_missing(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(
        filled,
        min(geometry.scale_x, geometry.scale_y),
        ctx[SIGMA_COLOR],
        ctx[SIGMA_SPATIAL],
        ctx[STRENGTH],
    )
    result[missing] = np.nan
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoBilateralDenoise",
    title=Text("Bilateral Denoise", "双边滤波降噪"),
    category=Text("Denoise", "降噪"),
    description=Text("Bilateral Denoise on FITS data.", "双边滤波降噪"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SIGMA_COLOR, SIGMA_SPATIAL, STRENGTH),
    components=(
        Slider(SIGMA_COLOR),
        Slider(SIGMA_SPATIAL),
        Slider(STRENGTH),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
