"""Mirror FITS images left to right about their vertical axis with Siril."""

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
RESULT = Output.image("result", label=node_locale_catalog.outputs.result)


def execute(ctx: NodeContext) -> None:
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=("mirrory",),
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilMirrorY",
    title=node_locale_catalog.title,
    category=node_locale_catalog.category,
    description=node_locale_catalog.description,
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(),
    components=(Preview(IMAGE, RESULT, default=RESULT),),
    execution=Batch(IMAGE),
    backend=execute,
)
