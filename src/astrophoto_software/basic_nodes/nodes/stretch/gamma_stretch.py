"""Gamma Stretch for FITS images."""

from math import isfinite

import numpy as np
from astropy.visualization import PowerStretch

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

GAMMA = Parameter.float(
    "gamma",
    localized_help_record=node_locale_catalog.parameters.gamma,
    default=1.0,
    min=0.1,
    max=5.0,
    step=0.1,
)


def process(pixels: Pixels, gamma: float) -> Pixels:
    if not isfinite(gamma) or gamma <= 0.0:
        raise ValueError("Gamma Stretch requires a finite positive gamma")
    exponent = 1.0 / gamma
    if not exponent.is_integer() and np.any(pixels < 0.0):
        raise ValueError("Gamma Stretch domain requires nonnegative pixels for a non-integer exponent")
    result = np.empty_like(pixels, dtype=np.float32)
    PowerStretch(a=exponent)(pixels, clip=False, out=result)
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[GAMMA])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoGammaStretchV2",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(GAMMA,),
    components=(
        Slider(GAMMA),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
