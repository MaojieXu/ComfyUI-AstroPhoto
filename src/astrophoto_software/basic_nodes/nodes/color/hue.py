"""Rotate HSV hue of an RGB image."""

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels, require_debayered
from .hsv import adjust_hsv

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

HUE = Parameter.float(
    "hue",
    label=Text("Hue", "色相"),
    default=0.0,
    min=-180.0,
    max=180.0,
    step=1.0,
    description=Text("Rotate hue in degrees around the HSV color wheel.", "以度为单位沿 HSV 色轮旋转色相。"),
)


def process(pixels: Pixels, hue: float = 0.0) -> Pixels:
    return adjust_hsv(pixels, hue=hue)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[HUE])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoHue",
    title=Text("Hue", "色相"),
    category=Text("Color Adjustment", "调色"),
    description=Text("Rotate HSV hue of an RGB image.", "旋转 RGB 图像的 HSV 色相。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(HUE,),
    components=(Slider(HUE), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
