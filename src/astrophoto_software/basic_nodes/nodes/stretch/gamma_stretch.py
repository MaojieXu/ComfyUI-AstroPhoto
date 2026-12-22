"""Gamma Stretch for FITS images."""

from math import isfinite

import numpy as np
from astropy.visualization import PowerStretch  # type: ignore[import-untyped]

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Slider,
    Text,
)

from ...environment import Pixels, require_debayered

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"), display_range=(0.0, 1.0))

GAMMA = Parameter.float(
    "gamma",
    label=Text("Gamma", "伽马"),
    default=1.0,
    min=0.1,
    max=5.0,
    step=0.1,
    description=Text(
        "Increase to lift values below one; 1 leaves pixels unchanged.",
        "增大可提亮小于 1 的像素；1 保持不变。",
    ),
)


def process(pixels: Pixels, gamma: float) -> Pixels:
    if not isfinite(gamma) or gamma <= 0.0:
        raise ValueError("Gamma Stretch requires a finite positive gamma")
    exponent = 1.0 / gamma
    if not exponent.is_integer() and np.any(pixels < 0.0):
        raise ValueError("Gamma Stretch domain requires nonnegative pixels for a non-integer exponent")
    result = np.empty_like(pixels, dtype=np.float32)
    PowerStretch(a=exponent)(pixels, clip=False, out=result)
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[GAMMA])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoGammaStretchV2",
    title=Text("Gamma Stretch", "伽马拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text(
        "Apply an unclipped power curve directly to the input pixels.",
        "直接对输入像素应用不截断的幂函数曲线。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(GAMMA,),
    components=(
        Slider(GAMMA),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
