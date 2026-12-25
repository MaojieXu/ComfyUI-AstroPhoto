"""Neutralize RGB sky levels to the median of their channel medians."""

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
SKY_REGION = Parameter.rect(
    "sky_region",
    localized_help_record=node_locale_catalog.parameters.sky_region,
    relative_to=IMAGE,
)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)
VIEW = Preview(IMAGE, RESULT, default=IMAGE)


def process(
    pixels: Pixels,
    region: tuple[int, int, int, int] | None,
) -> Pixels:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"Background Neutralization requires an RGB image, received {pixels.shape}")
    if region is None:
        raise ValueError("Background Neutralization requires a sky region")
    x, y, width, height = region
    image_height, image_width = pixels.shape[-2:]
    if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > image_width or y + height > image_height:
        raise ValueError(f"Background Neutralization sky region {region} is outside the image")
    estimator = MedianBackground()
    levels = np.asarray(
        [estimator(np.ma.masked_invalid(plane[y : y + height, x : x + width])) for plane in pixels],
        dtype=np.float64,
    )
    if not np.isfinite(levels).all():
        raise ValueError("Background Neutralization requires a finite median in every channel")
    target = np.median(levels)
    offsets = np.asarray(target - levels, dtype=np.float32)
    return np.asarray(pixels + offsets[:, None, None], dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    region = translate_display_rectangle(ctx[SKY_REGION], pixels.shape[-2], header)
    result = process(pixels, region)
    ctx.checkpoint()
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoBackgroundNeutralizationV2",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SKY_REGION,),
    components=(
        VIEW,
        RectSelector(VIEW, SKY_REGION),
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
