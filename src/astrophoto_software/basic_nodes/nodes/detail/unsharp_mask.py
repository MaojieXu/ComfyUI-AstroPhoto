"""Sharpen FITS image detail with an unsharp mask."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels, require_debayered, require_finite

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

RADIUS = Parameter.float(
    "radius",
    label=Text("Radius", "半径"),
    default=1.0,
    min=0.1,
    max=10.0,
    step=0.1,
    description=Text(
        "Gaussian blur radius in full-resolution pixels.",
        "全分辨率像素中的高斯模糊半径。",
    ),
)
AMOUNT = Parameter.float(
    "amount",
    label=Text("Amount", "强度"),
    default=0.5,
    min=0.0,
    max=4.0,
    step=0.05,
    description=Text(
        "Scale the detail added back to the input image.",
        "缩放叠加回输入图像的细节。",
    ),
)


def process(pixels: Pixels, radius: float, amount: float, scale: float = 1.0) -> Pixels:
    from skimage.filters import unsharp_mask

    sharpened = unsharp_mask(  # type: ignore[no-untyped-call]
        pixels,
        radius=radius * scale,
        amount=amount,
        preserve_range=True,
        channel_axis=0 if pixels.ndim == 3 else None,
    )
    return np.asarray(sharpened, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    require_finite(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(
        pixels,
        ctx[RADIUS],
        ctx[AMOUNT],
        min(geometry.scale_x, geometry.scale_y),
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoUnsharpMaskV2",
    title=Text("Unsharp Mask", "反锐化掩模"),
    category=Text("Detail", "细节处理"),
    description=Text(
        "Sharpen spatial detail with an unsharp mask.",
        "使用反锐化掩模增强空间细节。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(RADIUS, AMOUNT),
    components=(
        Slider(RADIUS),
        Slider(AMOUNT),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
