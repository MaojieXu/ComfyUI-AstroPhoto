"""Apply a Gaussian blur to FITS images with Siril."""

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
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


def build_operation(sigma: float) -> tuple[str, ...]:
    sigma_value = ranged_number("sigma", sigma, minimum=MIN_SIGMA)
    return ("gauss", repr(sigma_value))


def execute(ctx: NodeContext) -> None:
    operation = build_operation(ctx[SIGMA])
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilGaussianBlur",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SIGMA,),
    components=(
        NumberField(SIGMA),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
