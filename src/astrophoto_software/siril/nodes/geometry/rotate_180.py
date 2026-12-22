"""Rotate FITS images 180 degrees with Siril."""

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
        operation=("rotatePi",),
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilRotate180",
    title=Text("Rotate 180°", "旋转 180°"),
    category=Text("Geometry", "几何处理"),
    description=Text(
        "Rotate the image 180 degrees around its center without changing its dimensions.",
        "绕图像中心旋转 180 度，不改变图像尺寸。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(),
    components=(Preview(IMAGE, RESULT, default=RESULT),),
    execution=Batch(IMAGE),
    backend=execute,
)
