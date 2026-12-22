"""Log Stretch for FITS images."""

from math import isfinite

import numpy as np
from astropy.visualization import LogStretch  # type: ignore[import-untyped]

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
    label=Text("Strength", "强度"),
    default=100.0,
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
        raise ValueError("Log Stretch requires a finite positive strength")
    if np.any(pixels <= -1.0 / strength):
        raise ValueError("Log Stretch domain requires pixels greater than -1 / strength")
    result = np.empty_like(pixels, dtype=np.float32)
    LogStretch(a=strength)(pixels, clip=False, out=result)
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[STRENGTH])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoLogStretchV2",
    title=Text("Log Stretch", "对数拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text(
        "Apply an unclipped logarithmic curve directly to the input pixels.",
        "直接对输入像素应用不截断的对数曲线。",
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
