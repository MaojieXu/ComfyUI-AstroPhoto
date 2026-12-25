"""Crop FITS images using a display-oriented rectangle."""

import numpy as np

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
AREA = Parameter.rect(
    "area",
    localized_help_record=node_locale_catalog.parameters.area,
    relative_to=IMAGE,
)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)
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
    selection = translate_display_rectangle(ctx[AREA], pixels.shape[-2], header)
    result = process(pixels, selection)
    if result.shape != pixels.shape:
        header = ctx.env.grid_header(header)
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoCrop",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(AREA,),
    components=(VIEW, RectSelector(VIEW, AREA, crop_output=RESULT)),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
