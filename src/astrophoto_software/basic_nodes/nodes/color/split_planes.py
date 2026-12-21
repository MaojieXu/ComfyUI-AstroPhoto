"""Split a two-dimensional RGGB mosaic into four sample planes."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Preview, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RED = Output.image("red", label=Text("Red", "红色"))
GREEN_1 = Output.image("green_1", label=Text("Green 1", "绿色 1"))
GREEN_2 = Output.image("green_2", label=Text("Green 2", "绿色 2"))
BLUE = Output.image("blue", label=Text("Blue", "蓝色"))
OUTPUTS = (RED, GREEN_1, GREEN_2, BLUE)
OFFSETS = ((0, 0), (0, 1), (1, 0), (1, 1))


def split(pixels: Pixels) -> tuple[Pixels, ...]:
    if pixels.ndim != 2 or min(pixels.shape) < 2:
        raise ValueError(f"AstroPhotoSplitPlanes needs a 2D RGGB mosaic, received {pixels.shape}")
    return tuple(np.asarray(pixels[row::2, column::2], dtype=np.float32) for row, column in OFFSETS)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    width, height = ctx.geometry[IMAGE].original_size
    for port, plane, (row, column) in zip(OUTPUTS, split(pixels), OFFSETS, strict=True):
        ctx.checkpoint()
        ctx.output_sizes[port] = ((width + 1 - column) // 2, (height + 1 - row) // 2)
        ctx.env.save(plane, ctx.env.grid_header(header), ctx.output_path(port))


NODE = NodeDefinition(
    node_id="AstroPhotoSplitPlanes",
    title=Text("Split RGGB", "拆分 RGGB"),
    category=Text("Color", "色彩处理"),
    description=Text("Separate the four sample positions of an RGGB mosaic.", "按 RGGB 排列拆分四个采样平面。"),
    inputs=(IMAGE,),
    outputs=OUTPUTS,
    components=(Preview(IMAGE, *OUTPUTS, default=RED),),
    execution=Batch(IMAGE),
    backend=execute,
)
