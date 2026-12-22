"""Sharpen FITS image detail with Siril's unsharp mask."""

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Slider,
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
AMOUNT = Parameter.float(
    "amount",
    label=Text("Amount", "强度"),
    default=0.5,
    min=0.0,
    max=5.0,
    step=0.05,
    description=Text(
        "Strength of the detail added back to the input image.",
        "叠加回输入图像的细节强度。",
    ),
)


def build_operation(sigma: float, amount: float, scale: float = 1.0) -> tuple[str, ...]:
    sigma_value = ranged_number("sigma", sigma, minimum=MIN_SIGMA)
    amount_value = ranged_number("amount", amount, minimum=0.0, maximum=5.0)
    effective_sigma = sigma_value * scale
    return ("unsharp", repr(effective_sigma), repr(amount_value))


def execute(ctx: NodeContext) -> None:
    geometry = ctx.geometry[IMAGE]
    operation = build_operation(
        ctx[SIGMA],
        ctx[AMOUNT],
        min(geometry.scale_x, geometry.scale_y),
    )
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilUnsharpMask",
    title=Text("Unsharp Mask", "反锐化掩模"),
    category=Text("Detail", "细节处理"),
    description=Text(
        "Sharpen images with the formula input + amount * (input - blurred), using a Gaussian blur measured in full-resolution pixels.",
        "使用公式 input + amount * (input - blurred) 锐化图像，其中高斯模糊的 Sigma 以全分辨率像素为单位。",
    ),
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
