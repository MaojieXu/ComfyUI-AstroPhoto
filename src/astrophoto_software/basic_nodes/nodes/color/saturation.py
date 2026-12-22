"""Adjust HSV saturation of an RGB image."""

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels, require_debayered
from .hsv import adjust_hsv

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

SATURATION = Parameter.float(
    "saturation",
    label=Text("Saturation", "饱和度"),
    default=1.0,
    min=0.0,
    max=3.0,
    step=0.05,
    description=Text(
        "Scale HSV saturation; zero is grayscale and one preserves the input color.",
        "缩放 HSV 饱和度；0 为灰度，1 保持输入颜色。",
    ),
)


def process(pixels: Pixels, saturation: float = 1.0) -> Pixels:
    return adjust_hsv(pixels, saturation=saturation)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[SATURATION])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoSaturationV2",
    title=Text("Saturation", "饱和度"),
    category=Text("Color Adjustment", "调色"),
    description=Text("Adjust HSV saturation of an RGB image.", "调整 RGB 图像的 HSV 饱和度。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SATURATION,),
    components=(Slider(SATURATION), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
