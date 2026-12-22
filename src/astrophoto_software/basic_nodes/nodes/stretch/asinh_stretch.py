"""Asinh Stretch for FITS images."""

from math import isfinite

import numpy as np
from astropy.visualization import AsinhStretch  # type: ignore[import-untyped]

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

STRENGTH = Parameter.float(
    "strength",
    label=Text("Stretch Strength", "拉伸强度"),
    default=10.0,
    min=0.1,
    max=100.0,
    step=0.1,
    description=Text(
        "Increase to lift shadows and faint detail without clipping.",
        "增大可提亮暗部和微弱细节且不截断。",
    ),
)


def process(pixels: Pixels, strength: float) -> Pixels:
    if not isfinite(strength) or strength <= 0.0:
        raise ValueError("Asinh Stretch requires a finite positive strength")
    result = np.empty_like(pixels, dtype=np.float32)
    AsinhStretch(a=1.0 / strength)(pixels, clip=False, out=result)
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[STRENGTH])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoAsinhStretchV2",
    title=Text("Asinh Stretch", "反双曲正弦拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text(
        "Apply an unclipped asinh curve directly to the input pixels.",
        "直接对输入像素应用不截断的反双曲正弦曲线。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(STRENGTH,),
    components=(
        Slider(STRENGTH),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
