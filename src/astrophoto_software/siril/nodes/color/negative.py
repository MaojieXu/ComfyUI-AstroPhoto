"""Invert FITS image pixels with Siril."""

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Preview,
    load_i18n,
)

node_locale_catalog = load_i18n(__file__)

IMAGE = Input.image("image", label=node_locale_catalog.inputs.image)
RESULT = Output.image("result", label=node_locale_catalog.outputs.result, display_range=(0.0, 1.0))


def build_operation() -> tuple[str, ...]:
    return ("neg",)


def execute(ctx: NodeContext) -> None:
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=build_operation(),
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilNegative",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(),
    components=(Preview(IMAGE, RESULT, default=RESULT, linear_display=True),),
    execution=Batch(IMAGE),
    backend=execute,
)
