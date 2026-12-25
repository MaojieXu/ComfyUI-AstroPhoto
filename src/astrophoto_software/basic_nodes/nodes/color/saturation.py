"""Adjust HSV saturation of an RGB image."""

from astrophoto.nodes import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, load_i18n

from ...environment import Pixels, require_debayered
from .hsv import adjust_hsv

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

SATURATION = Parameter.float(
    "saturation",
    localized_help_record=node_locale_catalog.parameters.saturation,
    default=1.0,
    min=0.0,
    max=3.0,
    step=0.05,
)


def process(pixels: Pixels, saturation: float = 1.0) -> Pixels:
    return adjust_hsv(pixels, saturation=saturation)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[SATURATION])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoSaturationV2",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SATURATION,),
    components=(Slider(SATURATION), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
