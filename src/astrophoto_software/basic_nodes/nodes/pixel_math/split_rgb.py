"""Split an RGB FITS image into three monochrome outputs."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Preview, Text

from ...environment import Pixels, require_debayered

IMAGE = Input.image("image", label=Text("Image", "图像"))
RED = Output.image("red", label=Text("Red", "红"))
GREEN = Output.image("green", label=Text("Green", "绿"))
BLUE = Output.image("blue", label=Text("Blue", "蓝"))
OUTPUTS = (RED, GREEN, BLUE)


def process(pixels: Pixels) -> tuple[Pixels, Pixels, Pixels]:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"Split RGB requires an RGB image with shape (3, H, W), received {pixels.shape}")
    return (
        np.asarray(pixels[0], dtype=np.float32),
        np.asarray(pixels[1], dtype=np.float32),
        np.asarray(pixels[2], dtype=np.float32),
    )


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    header.pop("CTYPE3", None)
    for port, plane in zip(OUTPUTS, process(pixels), strict=True):
        ctx.checkpoint()
        ctx.env.save(plane, header.copy(), ctx.output_path(port))


NODE = NodeDefinition(
    node_id="AstroPhotoSplitRGB",
    title=Text("Split RGB", "拆分 RGB"),
    category=Text("Channels & Math", "通道与运算"),
    description=Text("Split an RGB image into red, green, and blue planes.", "将 RGB 图像拆分为红、绿、蓝三个平面。"),
    inputs=(IMAGE,),
    outputs=OUTPUTS,
    components=(Preview(IMAGE, *OUTPUTS, default=RED),),
    execution=Batch(IMAGE),
    backend=execute,
)
