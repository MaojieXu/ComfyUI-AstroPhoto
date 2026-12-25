"""Bin FITS images by averaging or summing square pixel blocks with Siril."""

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Toggle,
    load_i18n,
)

from ...adapter.arguments import boolean_value, ranged_integer

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)

COEFFICIENT = Parameter.integer(
    "coefficient",
    localized_help_record=node_locale_catalog.parameters.coefficient,
    default=2,
    min=2,
)
SUM = Parameter.boolean(
    "sum",
    localized_help_record=node_locale_catalog.parameters.sum,
    default=False,
)


def execute(ctx: NodeContext) -> None:
    coefficient = ranged_integer("coefficient", ctx[COEFFICIENT], minimum=2)
    sum_pixels = boolean_value("sum", ctx[SUM])
    width, height = ctx.input_sizes[IMAGE]
    if width % coefficient != 0 or height % coefficient != 0:
        raise ValueError(f"Image width and height must be divisible by coefficient {coefficient}")
    operation = ["binxy", str(coefficient)]
    if sum_pixels:
        operation.append("-sum")
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=tuple(operation),
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilPixelBinning",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(COEFFICIENT, SUM),
    components=(
        NumberField(COEFFICIENT),
        Toggle(SUM),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
