"""Multiply RGB channels by independent gains."""

import numpy as np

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
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

RED_GAIN = Parameter.float(
    "red_gain",
    localized_help_record=node_locale_catalog.parameters.red_gain,
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
)
GREEN_GAIN = Parameter.float(
    "green_gain",
    localized_help_record=node_locale_catalog.parameters.green_gain,
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
)
BLUE_GAIN = Parameter.float(
    "blue_gain",
    localized_help_record=node_locale_catalog.parameters.blue_gain,
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
)
VIEW = Preview(IMAGE, RESULT, default=RESULT)


def process(
    pixels: Pixels,
    red_gain: float = 1.0,
    green_gain: float = 1.0,
    blue_gain: float = 1.0,
) -> Pixels:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"RGB Gain requires an RGB image, received {pixels.shape}")
    gains = np.asarray((red_gain, green_gain, blue_gain), dtype=np.float32)[:, None, None]
    return np.asarray(pixels * gains, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[RED_GAIN], ctx[GREEN_GAIN], ctx[BLUE_GAIN])
    ctx.checkpoint()
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoRGBGain",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(RED_GAIN, GREEN_GAIN, BLUE_GAIN),
    components=(
        Slider(RED_GAIN),
        Slider(GREEN_GAIN),
        Slider(BLUE_GAIN),
        VIEW,
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
