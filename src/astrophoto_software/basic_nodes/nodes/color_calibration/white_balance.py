"""Balance RGB channels to positive reference medians relative to green."""

import numpy as np
from photutils.background import MedianBackground  # type: ignore[import-untyped]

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

IMAGE = Input.image("image", label=Text("Image", "图像"))
NEUTRAL_REFERENCE = Parameter.rect(
    "neutral_reference",
    label=Text("Neutral Reference", "中性参考"),
    relative_to=IMAGE,
    description=Text(
        "Required neutral reference rectangle used for white balance.",
        "必选单个中性参考矩形，用于计算白平衡。",
    ),
)
RESULT = Output.image("result", label=Text("Result", "结果"))
VIEW = Preview(IMAGE, RESULT, default=IMAGE)


def process(
    pixels: Pixels,
    region: tuple[int, int, int, int] | None,
) -> Pixels:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"White Balance requires an RGB image, received {pixels.shape}")
    if region is None:
        raise ValueError("White Balance requires a neutral reference region")
    x, y, width, height = region
    image_height, image_width = pixels.shape[-2:]
    if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > image_width or y + height > image_height:
        raise ValueError(f"White Balance neutral reference {region} is outside the image")
    reference = pixels[:, y : y + height, x : x + width]
    estimator = MedianBackground()
    medians = np.asarray(
        [estimator(np.ma.masked_invalid(plane)) for plane in reference],
        dtype=np.float64,
    )
    if not np.isfinite(medians).all() or np.any(medians <= 0):
        raise ValueError("White Balance requires positive robust medians for every reference channel")
    gains = np.asarray((medians[1] / medians[0], 1.0, medians[1] / medians[2]), dtype=np.float32)
    return np.asarray(pixels * gains[:, None, None], dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    region = matrix_rect(ctx[NEUTRAL_REFERENCE], pixels.shape[-2], header)
    result = process(pixels, region)
    ctx.checkpoint()
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoWhiteBalance",
    title=Text("White Balance", "白平衡"),
    category=Text("Color Calibration", "色彩校正"),
    description=Text(
        "Use robust median levels from the neutral reference to balance RGB to green.",
        "使用中性参考区域的稳健中位数，以绿色为基准缩放 RGB 通道。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(NEUTRAL_REFERENCE,),
    components=(
        VIEW,
        RectSelector(VIEW, NEUTRAL_REFERENCE),
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
