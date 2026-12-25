"""Limit pixel values to a minimum and maximum."""

import numpy as np

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, NumberField, Output, Parameter, Preview, load_i18n

from ...environment import Pixels

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)
MINIMUM = Parameter.float(
    "minimum",
    localized_help_record=node_locale_catalog.parameters.minimum,
    default=0.0,
    step=0.01,
)
MAXIMUM = Parameter.float(
    "maximum",
    localized_help_record=node_locale_catalog.parameters.maximum,
    default=1.0,
    step=0.01,
)


def process(pixels: Pixels, minimum: float = 0.0, maximum: float = 1.0) -> Pixels:
    if minimum > maximum:
        raise ValueError(f"Clip minimum {minimum} must not exceed maximum {maximum}")
    return np.asarray(np.clip(pixels, minimum, maximum), dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, ctx[MINIMUM], ctx[MAXIMUM])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoClip",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(MINIMUM, MAXIMUM),
    components=(NumberField(MINIMUM), NumberField(MAXIMUM), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
