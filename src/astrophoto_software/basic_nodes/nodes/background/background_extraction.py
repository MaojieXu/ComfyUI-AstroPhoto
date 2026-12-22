"""Estimate and subtract a per-plane photutils background model."""

import numpy as np
from photutils.background import Background2D  # type: ignore[import-untyped]

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Slider,
    Text,
)

from ...environment import Pixels, require_debayered

IMAGE = Input.image("image", label=Text("Image", "图像"))
BOX_SIZE = Parameter.integer(
    "box_size",
    label=Text("Box Size", "网格大小"),
    default=128,
    min=16,
    max=512,
    step=16,
    description=Text(
        "Background mesh size in original-image pixels; previews scale it with the frame.",
        "背景网格大小，按原图像素计；试算时随预览缩放。",
    ),
)
RESULT = Output.image("result", label=Text("Result", "结果"))
BACKGROUND = Output.image("background", label=Text("Background Model", "背景模型"))
VIEW = Preview(IMAGE, RESULT, BACKGROUND, default=RESULT)


def _scaled_box_size(box_size: int, scale: float, height: int, width: int) -> tuple[int, int]:
    scaled = max(1, round(box_size * scale))
    return min(height, scaled), min(width, scaled)


def _background_model(plane: Pixels, box_size: tuple[int, int]) -> Pixels:
    background = Background2D(plane, box_size=box_size, mask=~np.isfinite(plane))
    return np.asarray(background.background, dtype=np.float32)


def process(
    pixels: Pixels,
    box_size: int = 128,
    scale: float = 1.0,
) -> tuple[Pixels, Pixels]:
    if pixels.ndim == 2:
        source_planes = pixels[None, ...]
    elif pixels.ndim == 3 and pixels.shape[0] == 3:
        source_planes = pixels
    else:
        raise ValueError(f"Background Extraction requires a grayscale or RGB image, received {pixels.shape}")
    if box_size < 1:
        raise ValueError("Background Extraction box size must be positive")
    height, width = pixels.shape[-2:]
    box = _scaled_box_size(box_size, scale, height, width)
    model = np.empty_like(pixels, dtype=np.float32)
    model_planes = model[None, ...] if pixels.ndim == 2 else model
    for source_plane, model_plane in zip(source_planes, model_planes, strict=True):
        model_plane[...] = _background_model(source_plane, box)
    result = np.asarray(pixels - model, dtype=np.float32)
    return result, model


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    geometry = ctx.geometry[IMAGE]
    result, background = process(
        pixels,
        ctx[BOX_SIZE],
        min(geometry.scale_x, geometry.scale_y),
    )
    ctx.checkpoint()
    ctx.env.save(result, header.copy(), ctx.output_path(RESULT))
    ctx.env.save(background, header.copy(), ctx.output_path(BACKGROUND))


NODE = NodeDefinition(
    node_id="AstroPhotoBackgroundExtractionV2",
    title=Text("Background Extraction", "背景提取"),
    category=Text("Background", "背景"),
    description=Text(
        "Estimate and subtract a per-plane photutils background model.",
        "逐平面估计并扣除 photutils 背景模型。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT, BACKGROUND),
    parameters=(BOX_SIZE,),
    components=(
        Slider(BOX_SIZE),
        VIEW,
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
