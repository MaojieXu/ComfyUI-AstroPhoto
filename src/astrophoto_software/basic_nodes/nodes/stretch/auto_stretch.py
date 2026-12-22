"""Automatic ZScale and asinh stretch for FITS images."""

import numpy as np
from astropy.visualization import AsinhStretch, ManualInterval, ZScaleInterval  # type: ignore[import-untyped]

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Preview,
    Text,
)

from ...environment import Pixels, require_debayered

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"), display_range=(0.0, 1.0))
VIEW = Preview(IMAGE, RESULT, default=RESULT, linear_display=True)


def process(pixels: Pixels) -> Pixels:
    if not np.isfinite(pixels).any():
        raise ValueError("Auto Stretch requires at least one finite pixel")
    # ZScale already selects finite samples. Do not duplicate the full image.
    vmin, vmax = ZScaleInterval().get_limits(pixels)
    if not (np.isfinite(vmin) and np.isfinite(vmax) and vmax > vmin):
        raise ValueError("Auto Stretch cannot map a constant or invalid ZScale interval")
    result = np.empty_like(pixels, dtype=np.float32)
    ManualInterval(float(vmin), float(vmax))(pixels, clip=True, out=result)
    AsinhStretch(a=0.1)(result, clip=False, out=result)
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels)
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoAutoStretch",
    title=Text("Auto Stretch", "自动拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text(
        "Automatically stretch a shared interval with zscale and an asinh curve.",
        "使用 zscale 和反双曲正弦曲线自动拉伸共享区间。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(),
    components=(VIEW,),
    execution=Batch(IMAGE),
    backend=execute,
)
