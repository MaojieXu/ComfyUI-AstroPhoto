"""Linear Stretch for FITS images."""

from math import isfinite

import numpy as np
from astropy.visualization import ManualInterval

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    load_i18n,
)

from ...environment import Pixels, require_debayered

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result, display_range=(0.0, 1.0))

BLACK = Parameter.float(
    "black",
    localized_help_record=node_locale_catalog.parameters.black,
    default=0.0,
    step=0.01,
)
WHITE = Parameter.float(
    "white",
    localized_help_record=node_locale_catalog.parameters.white,
    default=1.0,
    step=0.01,
)


def process(pixels: Pixels, black: float, white: float) -> Pixels:
    if not (isfinite(black) and isfinite(white) and white > black):
        raise ValueError("Linear Stretch requires finite black and white levels with white greater than black")
    result = np.empty_like(pixels, dtype=np.float32)
    ManualInterval(black, white)(pixels, clip=False, out=result)
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[BLACK], ctx[WHITE])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoLinearStretchV2",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(BLACK, WHITE),
    components=(
        NumberField(BLACK),
        NumberField(WHITE),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
