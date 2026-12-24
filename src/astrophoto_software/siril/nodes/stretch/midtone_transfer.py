"""Apply Siril's midtones transfer function to FITS images."""

from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    Slider,
    Text,
)

from ...adapter.arguments import ranged_number

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"), display_range=(0.0, 1.0))

LOW = Parameter.float(
    "low",
    label=Text("Low", "低场"),
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.001,
    description=Text("Shadow clipping point.", "阴影截断点。"),
)
MID = Parameter.float(
    "mid",
    label=Text("Midtones Balance", "中间调平衡"),
    default=0.5,
    min=0.001,
    max=0.999,
    step=0.001,
    description=Text(
        "Midtones balance used by the nonlinear histogram stretch.",
        "非线性直方图拉伸使用的中间调平衡。",
    ),
)
HIGH = Parameter.float(
    "high",
    label=Text("High", "高场"),
    default=1.0,
    min=0.0,
    max=1.0,
    step=0.001,
    description=Text("Highlight clipping point.", "高光截断点。"),
)


def build_operation(low: float, mid: float, high: float) -> tuple[str, ...]:
    low_value = ranged_number("low", low, minimum=0.0, maximum=1.0)
    mid_value = ranged_number("mid", mid, minimum=0.001, maximum=0.999)
    high_value = ranged_number("high", high, minimum=0.0, maximum=1.0)
    if low_value >= high_value:
        raise ValueError("low must be less than high")
    return ("mtf", repr(low_value), repr(mid_value), repr(high_value))


def execute(ctx: NodeContext) -> None:
    operation = build_operation(
        ctx[LOW],
        ctx[MID],
        ctx[HIGH],
    )
    ctx.env.run_image(
        ctx[IMAGE],
        ctx.output_path(RESULT),
        operation=operation,
        cancel=ctx.checkpoint,
    )


NODE = NodeDefinition(
    node_id="AstroPhotoSirilMidtoneTransfer",
    title=Text("Midtone Transfer", "中间调变换"),
    category=Text("Stretch", "拉伸"),
    description=Text(
        "Apply Siril's midtones transfer function to FITS images.",
        "使用 Siril 的中间调传递函数处理 FITS 图像。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(LOW, MID, HIGH),
    components=(
        Slider(LOW),
        Slider(MID),
        Slider(HIGH),
        Preview(IMAGE, RESULT, default=RESULT, linear_display=True),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
