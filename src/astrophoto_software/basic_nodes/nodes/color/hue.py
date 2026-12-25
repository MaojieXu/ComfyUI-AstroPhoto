"""Rotate HSV hue of an RGB image."""

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, load_i18n

from ...environment import Pixels, require_debayered
from .hsv import adjust_hsv

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

HUE = Parameter.float(
    "hue",
    localized_help_record=node_locale_catalog.parameters.hue,
    default=0.0,
    min=-180.0,
    max=180.0,
    step=1.0,
)


def process(pixels: Pixels, hue: float = 0.0) -> Pixels:
    return adjust_hsv(pixels, hue=hue)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[HUE])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoHue",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(HUE,),
    components=(Slider(HUE), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
