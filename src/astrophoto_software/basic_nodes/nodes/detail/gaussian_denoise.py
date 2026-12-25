"""Smooth FITS image detail with a Gaussian filter."""

import numpy as np

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, load_i18n

from ...environment import Pixels, require_debayered, require_finite

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

SIGMA = Parameter.float(
    "sigma",
    localized_help_record=node_locale_catalog.parameters.sigma,
    default=0.8,
    min=0.1,
    max=10.0,
    step=0.1,
)


def process(pixels: Pixels, sigma: float) -> Pixels:
    from scipy.ndimage import gaussian_filter

    filtered = gaussian_filter(pixels, sigma=sigma, axes=(-2, -1))
    return np.asarray(filtered, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    require_finite(pixels)
    result = process(pixels, ctx[SIGMA])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoGaussianDenoiseV2",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SIGMA,),
    components=(
        Slider(SIGMA),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
