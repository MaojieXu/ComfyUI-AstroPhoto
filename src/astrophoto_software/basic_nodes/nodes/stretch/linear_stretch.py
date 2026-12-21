"""Linear Stretch for FITS images."""

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, NumberField, Output, Parameter, Preview, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"), display_range=(0.0, 1.0))

BLACK = Parameter.float(
    "black",
    label=Text("Black", "黑场"),
    default=0.0,
    step=0.01,
    description=Text("Lower to preserve shadows.", "降低以保留暗部。"),
)
WHITE = Parameter.float(
    "white",
    label=Text("White", "白场"),
    default=1.0,
    step=0.01,
    description=Text("Raise to preserve highlights.", "提高以保留高光。"),
)


def process(x: Pixels, black: float, white: float) -> Pixels:
    import numpy as np

    if white <= black:
        raise ValueError(f"Linear Stretch requires white ({white}) above black ({black})")
    return np.asarray(np.clip((x - black) / (white - black), 0, 1), dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, black=ctx[BLACK], white=ctx[WHITE])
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
    ),
    components=(NumberField(BLACK), NumberField(WHITE), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
