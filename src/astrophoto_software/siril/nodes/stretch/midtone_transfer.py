"""Apply Siril's midtones transfer function to FITS images."""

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

from ...adapter.arguments import ranged_number

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result, display_range=(0.0, 1.0))

LOW = Parameter.float(
    "low",
    localized_help_record=node_locale_catalog.parameters.low,
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.001,
)
MID = Parameter.float(
    "mid",
    localized_help_record=node_locale_catalog.parameters.mid,
    default=0.5,
    min=0.001,
    max=0.999,
    step=0.001,
)
HIGH = Parameter.float(
    "high",
    localized_help_record=node_locale_catalog.parameters.high,
    default=1.0,
    min=0.0,
    max=1.0,
    step=0.001,
)


def build_operation(low: float, mid: float, high: float) -> tuple[str, ...]:
    low_value = ranged_number("low", low, minimum=0.0, maximum=1.0)
    mid_value = ranged_number("mid", mid, minimum=0.001, maximum=0.999)
    high_value = ranged_number("high", high, minimum=0.0, maximum=1.0)
    if low_value >= high_value:
        raise ValueError("low must be less than high")
    return ("mtf", repr(low_value), repr(mid_value), repr(high_value))


def execute(ctx: NodeContext) -> None:
    operation = build_operation(
        ctx[LOW],
        ctx[MID],
        ctx[HIGH],
    )
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilMidtoneTransfer",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(LOW, MID, HIGH),
    components=(
        Slider(LOW),
        Slider(MID),
        Slider(HIGH),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
