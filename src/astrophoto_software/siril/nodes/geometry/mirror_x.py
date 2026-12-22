"""Flip FITS images about the horizontal axis with Siril."""

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Preview,
    Text,
)

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))


def build_operation() -> tuple[str, ...]:
    return ("mirrorx",)


def execute(ctx: NodeContext) -> None:
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=build_operation(),
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilMirrorX",
    title=Text("Horizontal Axis Mirror", "水平轴翻转"),
    category=Text("Geometry", "几何处理"),
    description=Text(
        "Flip the image about the horizontal axis, which swaps its top and bottom rows.",
        "沿水平轴翻转图像，即上下翻转。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(),
    components=(Preview(IMAGE, RESULT, default=RESULT),),
    execution=Batch(IMAGE),
    backend=execute,
)
