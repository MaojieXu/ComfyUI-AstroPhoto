"""Apply a Gaussian blur to FITS images with Siril."""

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Text,
)

from ...arguments import ranged_number

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

MIN_SIGMA = 0.01
SIGMA = Parameter.float(
    "sigma",
    label=Text("Sigma", "高斯标准差"),
    default=1.0,
    min=MIN_SIGMA,
    step=0.1,
    description=Text(
        "Gaussian blur standard deviation in full-resolution pixels.",
        "以全分辨率像素为单位的高斯模糊标准差。",
    ),
)


def build_operation(sigma: float, scale: float = 1.0) -> tuple[str, ...]:
    sigma_value = ranged_number("sigma", sigma, minimum=MIN_SIGMA)
    effective_sigma = sigma_value * scale
    return ("gauss", repr(effective_sigma))


def execute(ctx: NodeContext) -> None:
    geometry = ctx.geometry[IMAGE]
    operation = build_operation(
        ctx[SIGMA],
        min(geometry.scale_x, geometry.scale_y),
    )
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilGaussianBlur",
    title=Text("Gaussian Blur", "高斯模糊"),
    category=Text("Detail", "细节处理"),
    description=Text(
        "Apply a Gaussian blur using a standard deviation measured in full-resolution pixels.",
        "使用以全分辨率像素为单位的标准差应用高斯模糊。",
    ),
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
