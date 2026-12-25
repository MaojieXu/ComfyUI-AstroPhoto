"""Sharpen FITS image detail with an unsharp mask."""

import numpy as np

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, load_i18n

from ...environment import Pixels, require_debayered, require_finite

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

RADIUS = Parameter.float(
    "radius",
    localized_help_record=node_locale_catalog.parameters.radius,
    default=1.0,
    min=0.1,
    max=10.0,
    step=0.1,
)
AMOUNT = Parameter.float(
    "amount",
    localized_help_record=node_locale_catalog.parameters.amount,
    default=0.5,
    min=0.0,
    max=4.0,
    step=0.05,
)


def process(pixels: Pixels, radius: float, amount: float) -> Pixels:
    from skimage.filters import unsharp_mask

    sharpened = unsharp_mask(  # type: ignore[no-untyped-call]
        pixels,
        radius=radius,
        amount=amount,
        preserve_range=True,
        channel_axis=0 if pixels.ndim == 3 else None,
    )
    return np.asarray(sharpened, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    require_finite(pixels)
    result = process(pixels, ctx[RADIUS], ctx[AMOUNT])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoUnsharpMaskV2",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(RADIUS, AMOUNT),
    components=(
        Slider(RADIUS),
        Slider(AMOUNT),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
