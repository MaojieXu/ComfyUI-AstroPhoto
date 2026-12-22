"""Invert FITS image pixels with Siril."""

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
RESULT = Output.image(
    "result",
    label=Text("Result", "结果"),
    display_range=(0.0, 1.0),
)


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
    title=Text("Negative", "反相"),
    category=Text("Color", "色彩"),
    description=Text(
        "Rewrite the image pixels as a negative rather than switching the display mode; the formula for 32-bit images is 1 - value.",
        "将图像像素改写为负片，而不是切换显示模式；32 位图像的公式为 1 - value。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(),
    components=(Preview(IMAGE, RESULT, default=RESULT, linear_display=True),),
    execution=Batch(IMAGE),
    backend=execute,
)
