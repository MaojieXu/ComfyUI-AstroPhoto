"""Linear Stretch for FITS images."""

from math import isfinite

import numpy as np
from astropy.visualization import ManualInterval

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Text,
)

from ... import normalization
from ...environment import Pixels
from .controls import PERCENTILE_HIGH, PERCENTILE_LOW, RANGE_CONTROL, RANGE_MODE

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"), display_range=(0.0, 1.0))

BLACK = Parameter.float(
    "black",
    label=Text("Black", "黑场"),
    default=0.0,
    step=0.01,
    description=Text(
        "Manual mode uses the physical black level; automatic modes use the normalized black point. Lower to preserve shadows.",
        "手动模式作为物理黑场，自动模式作为归一化黑点。降低以保留暗部。",
    ),
)
WHITE = Parameter.float(
    "white",
    label=Text("White", "白场"),
    default=1.0,
    step=0.01,
    description=Text(
        "Manual mode uses the physical white level; automatic modes use the normalized white point. Raise to preserve highlights.",
        "手动模式作为物理白场，自动模式作为归一化白点。提高以保留高光。",
    ),
)


def process(
    x: Pixels,
    black: float,
    white: float,
    *,
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    low, high = input_range
    span = high - low
    effective_black = low + black * span
    effective_white = low + white * span
    if not (isfinite(effective_black) and isfinite(effective_white) and effective_white > effective_black):
        raise ValueError("Linear Stretch requires finite levels with white above black")
    result = np.empty_like(x, dtype=np.float32)
    ManualInterval(effective_black, effective_white)(x, out=result, clip=True)
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    mode = ctx[RANGE_MODE]
    bounds = normalization.image_range(
        ctx,
        IMAGE,
        pixels,
        mode,
        lower=ctx[PERCENTILE_LOW],
        upper=ctx[PERCENTILE_HIGH],
        manual=(ctx[BLACK], ctx[WHITE]),
    )
    result = process(
        pixels,
        0.0 if mode == "manual" else ctx[BLACK],
        1.0 if mode == "manual" else ctx[WHITE],
        input_range=bounds,
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoLinearStretch",
    title=Text("Linear Stretch", "线性拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text("Apply Linear Stretch to FITS pixels.", "对 FITS 图像进行线性拉伸。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(
        BLACK,
        WHITE,
        RANGE_MODE,
        PERCENTILE_LOW,
        PERCENTILE_HIGH,
    ),
    components=(
        NumberField(BLACK),
        NumberField(WHITE),
        RANGE_CONTROL,
        NumberField(PERCENTILE_LOW, advanced=True, visible_when=(RANGE_MODE, ("percentile",))),
        NumberField(PERCENTILE_HIGH, advanced=True, visible_when=(RANGE_MODE, ("percentile",))),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
