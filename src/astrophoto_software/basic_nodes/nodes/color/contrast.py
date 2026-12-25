"""Adjust contrast around an absolute pivot value."""

import numpy as np

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, NumberField, Output, Parameter, Preview, Slider, load_i18n

from ...environment import Pixels, require_debayered

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

CONTRAST = Parameter.float(
    "contrast",
    localized_help_record=node_locale_catalog.parameters.contrast,
    default=1.0,
    min=0.0,
    max=3.0,
    step=0.05,
)
PIVOT = Parameter.float(
    "pivot",
    localized_help_record=node_locale_catalog.parameters.pivot,
    default=0.5,
    step=0.01,
)


def process(pixels: Pixels, contrast: float = 1.0, pivot: float = 0.5) -> Pixels:
    return np.asarray((pixels - pivot) * contrast + pivot, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[CONTRAST], ctx[PIVOT])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoContrastV2",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(CONTRAST, PIVOT),
    components=(Slider(CONTRAST), NumberField(PIVOT), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
