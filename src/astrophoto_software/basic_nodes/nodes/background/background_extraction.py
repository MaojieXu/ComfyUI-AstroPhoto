"""Estimate and subtract a per-plane photutils background model."""

import numpy as np
from photutils.background import Background2D

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Slider,
    load_i18n,
)

from ...environment import Pixels, require_debayered

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
BOX_SIZE = Parameter.integer(
    "box_size",
    localized_help_record=node_locale_catalog.parameters.box_size,
    default=128,
    min=16,
    max=512,
    step=16,
)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)
BACKGROUND = Output.image("background", label=node_locale_catalog.outputs.background)
VIEW = Preview(IMAGE, RESULT, BACKGROUND, default=RESULT)


def _background_model(plane: Pixels, box_size: tuple[int, int]) -> Pixels:
    background = Background2D(plane, box_size=box_size, mask=~np.isfinite(plane))
    return np.asarray(background.background, dtype=np.float32)


def process(
    pixels: Pixels,
    box_size: int = 128,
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
    box = min(height, box_size), min(width, box_size)
    model = np.empty_like(pixels, dtype=np.float32)
    model_planes = model[None, ...] if pixels.ndim == 2 else model
    for source_plane, model_plane in zip(source_planes, model_planes, strict=True):
        model_plane[...] = _background_model(source_plane, box)
    result = np.asarray(pixels - model, dtype=np.float32)
    return result, model


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result, background = process(pixels, ctx[BOX_SIZE])
    ctx.checkpoint()
    ctx.env.save(result, header.copy(), ctx.output_path(RESULT))
    ctx.env.save(background, header.copy(), ctx.output_path(BACKGROUND))


NODE = NodeDefinition(
    node_id="AstroPhotoBackgroundExtractionV2",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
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
