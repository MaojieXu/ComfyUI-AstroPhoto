"""Mirror FITS images left to right about their vertical axis with Siril."""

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


def execute(ctx: NodeContext) -> None:
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=("mirrory",),
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilMirrorY",
    title=Text("Vertical Axis Mirror", "垂直轴翻转"),
    category=Text("Geometry", "几何处理"),
    description=Text(
        "Flip FITS images about the vertical axis with Siril, mirroring left and right.",
        "使用 Siril 沿垂直轴翻转 FITS 图像，即左右镜像。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(),
    components=(Preview(IMAGE, RESULT, default=RESULT),),
    execution=Batch(IMAGE),
    backend=execute,
)
