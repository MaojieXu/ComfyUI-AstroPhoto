"""Create a binary mask for monochrome pixels above a threshold."""

import numpy as np

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Toggle,
    load_i18n,
)

from ...environment import Pixels

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result, display_range=(0.0, 1.0))
THRESHOLD = Parameter.float(
    "threshold",
    localized_help_record=node_locale_catalog.parameters.threshold,
    default=0.5,
    step=0.01,
)
INVERT = Parameter.boolean(
    "invert",
    localized_help_record=node_locale_catalog.parameters.invert,
    default=False,
)


def process(pixels: Pixels, threshold: float = 0.5, invert: bool = False) -> Pixels:
    pixels = np.asarray(pixels, dtype=np.float32)
    if pixels.ndim != 2:
        raise ValueError(f"Threshold Mask requires a monochrome image, received {pixels.shape}")
    missing = np.isnan(pixels)
    selected = pixels > threshold
    if invert:
        selected = ~selected & ~missing
    result = selected.astype(np.float32)
    result[missing] = np.nan
    return result


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, ctx[THRESHOLD], ctx[INVERT])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoThresholdMask",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(THRESHOLD, INVERT),
    components=(NumberField(THRESHOLD), Toggle(INVERT), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
