"""Automatic ZScale and asinh stretch for FITS images."""

import numpy as np
from astropy.visualization import AsinhStretch, ManualInterval, ZScaleInterval

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Preview,
    load_i18n,
)

from ...environment import Pixels, require_debayered

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result, display_range=(0.0, 1.0))
VIEW = Preview(IMAGE, RESULT, default=RESULT, linear_display=True)


def process(pixels: Pixels) -> Pixels:
    if not np.isfinite(pixels).any():
        raise ValueError("Auto Stretch requires at least one finite pixel")
    # ZScale already selects finite samples. Do not duplicate the full image.
    vmin, vmax = ZScaleInterval().get_limits(pixels)
    if not (np.isfinite(vmin) and np.isfinite(vmax) and vmax > vmin):
        raise ValueError("Auto Stretch cannot map a constant or invalid ZScale interval")
    result = np.empty_like(pixels, dtype=np.float32)
    ManualInterval(float(vmin), float(vmax))(pixels, clip=True, out=result)
    AsinhStretch(a=0.1)(result, clip=False, out=result)
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels)
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoAutoStretch",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(),
    components=(VIEW,),
    execution=Batch(IMAGE),
    backend=execute,
)
