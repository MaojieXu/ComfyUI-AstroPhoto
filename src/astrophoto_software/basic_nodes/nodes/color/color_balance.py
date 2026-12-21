"""Apply independent channel gains to RGB FITS images."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text

from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

RED_GAIN = Parameter.float(
    "red_gain",
    label=Text("Red Gain", "红增益"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
    description=Text("Increase red gain to correct a weak channel.", "增大以补偿通道偏弱。"),
)
GREEN_GAIN = Parameter.float(
    "green_gain",
    label=Text("Green Gain", "绿增益"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
    description=Text("Increase green gain to correct a weak channel.", "增大以补偿通道偏弱。"),
)
BLUE_GAIN = Parameter.float(
    "blue_gain",
    label=Text("Blue Gain", "蓝增益"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
    description=Text("Increase blue gain to correct a weak channel.", "增大以补偿通道偏弱。"),
)


def process(pixels: Pixels, red_gain: float, green_gain: float, blue_gain: float) -> Pixels:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"Expected three RGB planes, received {pixels.shape}")
    gains = np.asarray([red_gain, green_gain, blue_gain], dtype=pixels.dtype)[:, None, None]
    return np.asarray(pixels * gains, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    result = process(pixels, ctx[RED_GAIN], ctx[GREEN_GAIN], ctx[BLUE_GAIN])
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoColorBalance",
    title=Text("Color Balance", "色彩平衡"),
    category=Text("Color", "色彩处理"),
    description=Text("Color Balance on FITS data.", "色彩平衡"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(RED_GAIN, GREEN_GAIN, BLUE_GAIN),
    components=(
        Slider(RED_GAIN),
        Slider(GREEN_GAIN),
        Slider(BLUE_GAIN),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
