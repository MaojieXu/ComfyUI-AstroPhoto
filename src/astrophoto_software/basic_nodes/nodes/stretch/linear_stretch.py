"""Linear Stretch for FITS images."""

from math import isfinite

import numpy as np
from astropy.visualization import ManualInterval  # type: ignore[import-untyped]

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

from ...environment import Pixels, require_debayered

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"), display_range=(0.0, 1.0))

BLACK = Parameter.float(
    "black",
    label=Text("Black", "黑场"),
    default=0.0,
    step=0.01,
    description=Text("Input value mapped to zero.", "映射为零的输入值。"),
)
WHITE = Parameter.float(
    "white",
    label=Text("White", "白场"),
    default=1.0,
    step=0.01,
    description=Text("Input value mapped to one.", "映射为一的输入值。"),
)


def process(pixels: Pixels, black: float, white: float) -> Pixels:
    if not (isfinite(black) and isfinite(white) and white > black):
        raise ValueError("Linear Stretch requires finite black and white levels with white greater than black")
    result = np.empty_like(pixels, dtype=np.float32)
    ManualInterval(black, white)(pixels, clip=False, out=result)
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[BLACK], ctx[WHITE])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoLinearStretchV2",
    title=Text("Linear Stretch", "线性拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text(
        "Map black to zero and white to one without clipping.",
        "将黑场映射为零、白场映射为一，且不截断范围外像素。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(BLACK, WHITE),
    components=(
        NumberField(BLACK),
        NumberField(WHITE),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
