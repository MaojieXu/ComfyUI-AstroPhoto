"""Log Stretch for FITS images."""

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "输入图像"))
RESULT = Output.image("result", label=Text("Result", "处理结果"), display_range=(0.0, 1.0))

STRENGTH = Parameter.float(
    "strength",
    label=Text("Strength", "强度"),
    default=10.0,
    min=0.1,
    max=100,
    step=0.1,
    description=Text("Increase to lift shadows. Use normalized input.", "提高以提亮暗部，输入需归一化。"),
)


def process(x: Pixels, strength: float) -> Pixels:
    from collections.abc import Callable

    from astropy.visualization import LogStretch

    build: Callable[..., Callable[..., Pixels]] = LogStretch
    return build(a=strength)(x, clip=True)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, strength=ctx[STRENGTH])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoLogStretch",
    title=Text("Log Stretch", "对数拉伸"),
    category=Text("Stretch", "拉伸"),
    description=Text("Apply Log Stretch to FITS pixels.", "对 FITS 图像进行对数拉伸。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(STRENGTH,),
    components=(Slider(STRENGTH), Preview(IMAGE, RESULT, default=RESULT)),
    execution=Batch(IMAGE),
    backend=execute,
)
