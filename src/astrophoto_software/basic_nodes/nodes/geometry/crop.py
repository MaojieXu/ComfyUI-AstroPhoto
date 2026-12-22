"""Crop FITS images using a display-oriented rectangle."""

import numpy as np

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    RectSelector,
    Text,
)

from astrophoto.node_sdk.fits import matrix_rect

from ...environment import Pixels, require_debayered

IMAGE = Input.image("image", label=Text("Image", "输入"))
AREA = Parameter.rect(
    "area",
    label=Text("Crop Area", "裁剪区域"),
    relative_to=IMAGE,
    description=Text("Area to keep. Empty keeps the full image.", "保留的区域，留空时保留整张图像。"),
)
RESULT = Output.image("result", label=Text("Result", "结果"))
VIEW = Preview(IMAGE, RESULT, default=IMAGE)


def process(pixels: Pixels, area: tuple[int, int, int, int] | None) -> Pixels:
    if area is None:
        return pixels
    x, y, width, height = area
    if x + width > pixels.shape[-1] or y + height > pixels.shape[-2]:
        raise ValueError(f"Rectangle {area} exceeds image shape {pixels.shape}")
    return np.asarray(pixels[..., y : y + height, x : x + width], dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    selection = matrix_rect(ctx[AREA], pixels.shape[-2], header)
    result = process(pixels, selection)
    if result.shape != pixels.shape:
        header = ctx.env.grid_header(header)
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoCrop",
    title=Text("Crop", "裁剪"),
    category=Text("Geometry", "几何处理"),
    description=Text(
        "Keep the selected rectangle or the full image if no area is selected.",
        "保留所选矩形区域，未选区域时保留整张图像。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(AREA,),
    components=(VIEW, RectSelector(VIEW, AREA, crop_output=RESULT)),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
