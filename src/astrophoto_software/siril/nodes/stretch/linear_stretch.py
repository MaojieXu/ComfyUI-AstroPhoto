"""Linearly stretch FITS images with Siril."""

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Select,
    Slider,
    Toggle,
    load_i18n,
)

from ...adapter.arguments import boolean_value, choice_value, ranged_number

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result, display_range=(0.0, 1.0))

CLIP_MODES = ("rgbblend", "clip", "rescale", "globalrescale")
BLACKPOINT = Parameter.float(
    "blackpoint",
    localized_help_record=node_locale_catalog.parameters.blackpoint,
    default=0.0,
    min=0.0,
    max=0.99,
    step=0.001,
)
SATURATION = Parameter.boolean(
    "saturation",
    localized_help_record=node_locale_catalog.parameters.saturation,
    default=False,
)
CLIP_MODE = Parameter.choice(
    "clipmode",
    localized_help_record=node_locale_catalog.parameters.clipmode,
    default="rgbblend",
    options=CLIP_MODES,
)


def build_operation(blackpoint: float, saturation: bool, clipmode: str) -> tuple[str, ...]:
    blackpoint_value = ranged_number("blackpoint", blackpoint, minimum=0.0, maximum=0.99)
    saturation_value = boolean_value("saturation", saturation)
    clipmode_value = choice_value("clip mode", clipmode, CLIP_MODES)
    operation = ["linstretch", f"-BP={repr(blackpoint_value)}"]
    if saturation_value:
        operation.append("-sat")
    operation.append(f"-clipmode={clipmode_value}")
    return tuple(operation)


def execute(ctx: NodeContext) -> None:
    blackpoint = ctx[BLACKPOINT]
    saturation = ctx[SATURATION]
    clipmode = ctx[CLIP_MODE]
    operation = build_operation(blackpoint, saturation, clipmode)
    if saturation:
        required_image_shape = ctx.env.inspect_image_shape(ctx[IMAGE])
        if len(required_image_shape) != 3 or required_image_shape[0] != 3:
            raise ValueError("saturation requires a three-channel RGB image")
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilLinearStretch",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(BLACKPOINT, SATURATION, CLIP_MODE),
    components=(
        Slider(BLACKPOINT),
        Toggle(SATURATION),
        Select(CLIP_MODE),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
