"""Change RGB saturation relative to luminance."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

SATURATION = Parameter.float(
    "saturation",
    label=Text("Saturation", "饱和度"),
    default=1.0,
    min=0.0,
    max=3.0,
    step=0.05,
    description=Text("Zero gives grayscale, one preserves color.", "零为灰度，一保持原色。"),
)


def process(pixels: Pixels, saturation: float) -> Pixels:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"Expected three RGB planes, received {pixels.shape}")
    luminance = pixels[0] * 0.2126 + pixels[1] * 0.7152 + pixels[2] * 0.0722
    return np.asarray(luminance + saturation * (pixels - luminance), dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, ctx[SATURATION])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoSaturation",
    title=Text("Saturation", "饱和度"),
    category=Text("Color", "色彩处理"),
    description=Text("Saturation on FITS data.", "饱和度"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SATURATION,),
    components=(Slider(SATURATION), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
