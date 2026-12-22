"""Merge three monochrome FITS images into RGB."""

import numpy as np

from astrophoto.node_sdk import Input, NodeContext, NodeDefinition, Output, Preview, Text

from ...environment import Pixels, require_debayered

RED = Input.image("red", label=Text("Red", "红"))
GREEN = Input.image("green", label=Text("Green", "绿"))
BLUE = Input.image("blue", label=Text("Blue", "蓝"))
RESULT = Output.image("result", label=Text("RGB", "RGB"))


def process(red: Pixels, green: Pixels, blue: Pixels) -> Pixels:
    channels = (red, green, blue)
    for name, pixels in zip(("red", "green", "blue"), channels, strict=True):
        if pixels.ndim != 2:
            raise ValueError(f"Merge RGB requires monochrome channels; {name} has shape {pixels.shape}")
        if pixels.shape != red.shape:
            raise ValueError(f"Merge RGB {name} shape {pixels.shape} differs from red {red.shape}")
    return np.asarray(np.stack(channels, axis=0), dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    red, header = ctx.env.load(ctx[RED])
    green, green_header = ctx.env.load(ctx[GREEN])
    blue, blue_header = ctx.env.load(ctx[BLUE])
    for input_header in (header, green_header, blue_header):
        require_debayered(input_header)
    result = process(red, green, blue)
    for key in ("FILTER", "BAYERPAT", "XBAYROFF", "YBAYROFF"):
        header.pop(key, None)
    header["CTYPE3"] = "RGB"
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMergeRGBV2",
    title=Text("Merge RGB", "合并 RGB"),
    category=Text("Channels & Math", "通道与运算"),
    description=Text("Combine three aligned monochrome images into RGB.", "将三张对齐的单色图像合并为 RGB。"),
    inputs=(RED, GREEN, BLUE),
    outputs=(RESULT,),
    components=(Preview(RED, GREEN, BLUE, RESULT, default=RESULT),),
    backend=execute,
)
