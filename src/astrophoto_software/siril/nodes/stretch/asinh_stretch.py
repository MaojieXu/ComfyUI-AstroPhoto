"""Asinh stretch FITS images with Siril."""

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
STRETCH = Parameter.float(
    "stretch",
    localized_help_record=node_locale_catalog.parameters.stretch,
    default=10.0,
    min=1.0,
    max=1000.0,
    step=0.1,
)
OFFSET = Parameter.float(
    "offset",
    localized_help_record=node_locale_catalog.parameters.offset,
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.01,
)
HUMAN = Parameter.boolean(
    "human",
    localized_help_record=node_locale_catalog.parameters.human,
    default=False,
)
CLIP_MODE = Parameter.choice(
    "clipmode",
    localized_help_record=node_locale_catalog.parameters.clipmode,
    default="rgbblend",
    options=CLIP_MODES,
)


def build_operation(stretch: float, offset: float, human: bool, clipmode: str) -> tuple[str, ...]:
    stretch_value = ranged_number("stretch", stretch, minimum=1.0, maximum=1000.0)
    offset_value = ranged_number("offset", offset, minimum=0.0, maximum=1.0)
    human_value = boolean_value("human", human)
    clipmode_value = choice_value("clip mode", clipmode, CLIP_MODES)
    operation = ["asinh"]
    if human_value:
        operation.append("-human")
    operation.extend((repr(stretch_value), repr(offset_value), f"-clipmode={clipmode_value}"))
    return tuple(operation)


def execute(ctx: NodeContext) -> None:
    operation = build_operation(
        ctx[STRETCH],
        ctx[OFFSET],
        ctx[HUMAN],
        ctx[CLIP_MODE],
    )
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilAsinhStretch",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(STRETCH, OFFSET, HUMAN, CLIP_MODE),
    components=(
        Slider(STRETCH),
        Slider(OFFSET),
        Toggle(HUMAN),
        Select(CLIP_MODE),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
