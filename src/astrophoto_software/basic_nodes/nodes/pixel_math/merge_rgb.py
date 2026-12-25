"""Merge three monochrome FITS images into RGB."""

import numpy as np

from astrophoto.nodes import Input, NodeContext, NodeDefinition, Output, Preview, load_i18n

from ...environment import Pixels, require_debayered

node_locale_catalog = load_i18n(__file__)

RED = Input.image("red", label=node_locale_catalog.inputs.red)
GREEN = Input.image("green", label=node_locale_catalog.inputs.green)
BLUE = Input.image("blue", label=node_locale_catalog.inputs.blue)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)


def process(red: Pixels, green: Pixels, blue: Pixels) -> Pixels:
    channels = (red, green, blue)
    for name, pixels in zip(("red", "green", "blue"), channels, strict=True):
        if pixels.ndim != 2:
            raise ValueError(f"Merge RGB requires monochrome channels; {name} has shape {pixels.shape}")
        if pixels.shape != red.shape:
            raise ValueError(f"Merge RGB {name} shape {pixels.shape} differs from red {red.shape}")
    return np.asarray(np.stack(channels, axis=0), dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    red, header = ctx.env.load(ctx[RED])
    green, green_header = ctx.env.load(ctx[GREEN])
    blue, blue_header = ctx.env.load(ctx[BLUE])
    for input_header in (header, green_header, blue_header):
        require_debayered(input_header)
    result = process(red, green, blue)
    for key in ("FILTER", "BAYERPAT", "XBAYROFF", "YBAYROFF"):
        header.pop(key, None)
    header["CTYPE3"] = "RGB"
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMergeRGBV2",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(RED, GREEN, BLUE),
    outputs=(RESULT,),
    components=(Preview(RED, GREEN, BLUE, RESULT, default=RESULT),),
    backend=execute,
)
