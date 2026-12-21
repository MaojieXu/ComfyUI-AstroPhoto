"""Combine three monochrome FITS planes into one RGB image."""

import numpy as np

from astrophoto.node_sdk import Input, NodeContext, NodeDefinition, Output, Preview, Text

from ...environment import Pixels

RED = Input.image("red", label=Text("Red", "红"))
GREEN = Input.image("green", label=Text("Green", "绿"))
BLUE = Input.image("blue", label=Text("Blue", "蓝"))
RESULT = Output.image("result", label=Text("RGB", "RGB"))


def process(red: Pixels, green: Pixels, blue: Pixels) -> Pixels:
    rgb = np.empty((3, *red.shape), dtype=np.float32)
    for index, (channel, pixels) in enumerate(zip("RGB", (red, green, blue), strict=True)):
        if pixels.ndim != 2:
            raise ValueError(f"Merge RGB: {channel} requires a monochrome image, got shape {pixels.shape}")
        if pixels.shape != red.shape:
            raise ValueError(f"Merge RGB: {channel} shape {pixels.shape} differs from R {red.shape}")
        rgb[index] = pixels
    return rgb


def execute(ctx: NodeContext) -> None:
    sizes = {field.id: ctx.geometry[field].original_size for field in (RED, GREEN, BLUE)}
    if len(set(sizes.values())) != 1:
        raise ValueError(f"Merge RGB: original channel dimensions differ: {sizes}")
    red, header = ctx.env.load(ctx[RED])
    green, _ = ctx.env.load(ctx[GREEN])
    blue, _ = ctx.env.load(ctx[BLUE])
    rgb = process(red, green, blue)
    for key in ("FILTER", "BAYERPAT", "XBAYROFF", "YBAYROFF"):
        header.pop(key, None)
    header["CTYPE3"] = "RGB"
    ctx.env.save(rgb, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMergeRGB",
    title=Text("Merge RGB", "合并 RGB"),
    category=Text("Color", "色彩处理"),
    description=Text(
        "Combine three aligned monochrome FITS images without stretching or resampling.",
        "按红、绿、蓝顺序合并三张已对齐的单色 FITS，不拉伸或重采样。",
    ),
    inputs=(RED, GREEN, BLUE),
    outputs=(RESULT,),
    components=(Preview(RED, GREEN, BLUE, RESULT, default=RESULT),),
    backend=execute,
)
