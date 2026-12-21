"""Gamma Stretch for FITS images."""

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"), display_range=(0.0, 1.0))

GAMMA = Parameter.float(
    "gamma",
    label=Text("Gamma", "伽马"),
    default=2.2,
    min=0.1,
    max=5.0,
    step=0.1,
    description=Text("Increase to lift shadows. Use normalized input.", "提高以提亮暗部，输入需归一化。"),
)


def process(x: Pixels, gamma: float) -> Pixels:
    from collections.abc import Callable

    from astropy.visualization import PowerStretch

    build: Callable[..., Callable[..., Pixels]] = PowerStretch
    return build(a=1 / gamma)(x, clip=True)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, gamma=ctx[GAMMA])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoGammaStretch",
    title=Text("Gamma Stretch", "伽马拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text("Apply Gamma Stretch to FITS pixels.", "对 FITS 图像进行伽马拉伸。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(GAMMA,),
    components=(Slider(GAMMA), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
