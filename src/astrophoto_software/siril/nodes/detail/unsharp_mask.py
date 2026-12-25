"""Sharpen FITS image detail with Siril's unsharp mask."""

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Slider,
    load_i18n,
)

from ...adapter.arguments import ranged_number

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

MIN_SIGMA = 0.01
SIGMA = Parameter.float(
    "sigma",
    localized_help_record=node_locale_catalog.parameters.sigma,
    default=1.0,
    min=MIN_SIGMA,
    step=0.1,
)
AMOUNT = Parameter.float(
    "amount",
    localized_help_record=node_locale_catalog.parameters.amount,
    default=0.5,
    min=0.0,
    max=5.0,
    step=0.05,
)


def build_operation(sigma: float, amount: float) -> tuple[str, ...]:
    sigma_value = ranged_number("sigma", sigma, minimum=MIN_SIGMA)
    amount_value = ranged_number("amount", amount, minimum=0.0, maximum=5.0)
    return ("unsharp", repr(sigma_value), repr(amount_value))


def execute(ctx: NodeContext) -> None:
    operation = build_operation(ctx[SIGMA], ctx[AMOUNT])
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilUnsharpMask",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SIGMA, AMOUNT),
    components=(
        NumberField(SIGMA),
        Slider(AMOUNT),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
