"""Log Stretch for FITS images."""

from math import isfinite

import numpy as np
from astropy.visualization import LogStretch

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
RESULT = Output.image("result", label=node_locale_catalog.outputs.result, display_range=(0.0, 1.0))

STRENGTH = Parameter.float(
    "strength",
    localized_help_record=node_locale_catalog.parameters.strength,
    default=100.0,
    min=0.1,
    max=100.0,
    step=0.1,
)


def process(pixels: Pixels, strength: float) -> Pixels:
    if not isfinite(strength) or strength <= 0.0:
        raise ValueError("Log Stretch requires a finite positive strength")
    if np.any(pixels <= -1.0 / strength):
        raise ValueError("Log Stretch domain requires pixels greater than -1 / strength")
    result = np.empty_like(pixels, dtype=np.float32)
    LogStretch(a=strength)(pixels, clip=False, out=result)
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[STRENGTH])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoLogStretchV2",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(STRENGTH,),
    components=(
        Slider(STRENGTH),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
