"""Filter FITS image detail with a spatial median kernel."""

import numpy as np

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Select, load_i18n

from ...environment import Pixels, require_debayered, require_finite

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

SIZE = Parameter.choice(
    "size",
    localized_help_record=node_locale_catalog.parameters.size,
    default="3",
    options=("3", "5", "7"),
)


def process(pixels: Pixels, size: int) -> Pixels:
    from scipy.ndimage import median_filter

    filtered = median_filter(pixels, size=size, axes=(-2, -1))
    return np.asarray(filtered, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    require_finite(pixels)
    result = process(pixels, int(ctx[SIZE]))
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoMedianFilter",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SIZE,),
    components=(
        Select(SIZE),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
