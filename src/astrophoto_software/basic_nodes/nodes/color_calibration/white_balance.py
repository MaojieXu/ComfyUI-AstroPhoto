"""Balance RGB channels to positive reference medians relative to green."""

import numpy as np
from photutils.background import MedianBackground

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    RectSelector,
    load_i18n,
)

from ...environment import Pixels, require_debayered, translate_display_rectangle

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
NEUTRAL_REFERENCE = Parameter.rect(
    "neutral_reference",
    localized_help_record=node_locale_catalog.parameters.neutral_reference,
    relative_to=IMAGE,
)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)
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
    region = translate_display_rectangle(ctx[NEUTRAL_REFERENCE], pixels.shape[-2], header)
    result = process(pixels, region)
    ctx.checkpoint()
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoWhiteBalance",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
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
