"""Asinh Stretch for FITS images."""

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"), display_range=(0.0, 1.0))

STRENGTH = Parameter.float(
    "strength",
    label=Text("Stretch Strength", "拉伸强度"),
    default=10.0,
    min=0.1,
    max=100.0,
    step=0.1,
    description=Text(
        "Increase to brighten faint details. Input pixels are normalized to [0, 1] before stretching.",
        "增大强度可提亮暗部细节。拉伸前会将输入像素归一化到 [0, 1]。",
    ),
)
BLACK_POINT = Parameter.float(
    "black_point",
    label=Text("Black Point", "黑点"),
    default=0.0,
    min=0.0,
    max=0.99,
    step=0.0001,
    description=Text(
        "Set the normalized level that maps to black before stretching.",
        "设定拉伸前映射为黑色的归一化亮度。",
    ),
)
MIDTONE = Parameter.float(
    "midtone",
    label=Text("Midtone", "中间调"),
    default=0.5,
    min=0.01,
    max=0.99,
    step=0.01,
    description=Text(
        "Lower to brighten the processed image. 0.50 leaves the asinh result unchanged.",
        "降低中间调可提亮处理结果。0.50 保持反双曲正弦拉伸的原有亮度。",
    ),
)


def process(
    x: Pixels,
    strength: float,
    *,
    black_point: float = 0.0,
    midtone: float = 0.5,
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    from collections.abc import Callable

    from astropy.visualization import AsinhStretch

    build: Callable[..., Callable[..., Pixels]] = AsinhStretch
    low, high = input_range
    black = low + black_point * (high - low)
    unit = x if (black, high) == (0.0, 1.0) else (x - black) / (high - black)
    stretched = build(a=1 / strength)(unit, clip=True)
    if midtone == 0.5:
        return stretched
    return (1 - midtone) * stretched / (midtone + (1 - 2 * midtone) * stretched)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(
        pixels,
        strength=ctx[STRENGTH],
        black_point=ctx[BLACK_POINT],
        midtone=ctx[MIDTONE],
        input_range=ctx.input_ranges[IMAGE],
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoAsinhStretch",
    title=Text("Asinh Stretch", "反双曲正弦拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text("Apply Asinh Stretch to FITS pixels.", "对 FITS 图像进行反双曲正弦拉伸。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(
        STRENGTH,
        BLACK_POINT,
        MIDTONE,
    ),
    components=(Slider(STRENGTH), Slider(BLACK_POINT), Slider(MIDTONE), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
