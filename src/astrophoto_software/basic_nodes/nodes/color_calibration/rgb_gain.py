"""Multiply RGB channels by independent gains."""

import numpy as np

from astrophoto.node_sdk import (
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

from ...environment import Pixels, require_debayered

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

RED_GAIN = Parameter.float(
    "red_gain",
    label=Text("Red Gain", "红增益"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
    description=Text("Scale the red channel without clipping.", "缩放红色通道，不截断。"),
)
GREEN_GAIN = Parameter.float(
    "green_gain",
    label=Text("Green Gain", "绿增益"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
    description=Text("Scale the green channel without clipping.", "缩放绿色通道，不截断。"),
)
BLUE_GAIN = Parameter.float(
    "blue_gain",
    label=Text("Blue Gain", "蓝增益"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.01,
    description=Text("Scale the blue channel without clipping.", "缩放蓝色通道，不截断。"),
)
VIEW = Preview(IMAGE, RESULT, default=RESULT)


def process(
    pixels: Pixels,
    red_gain: float = 1.0,
    green_gain: float = 1.0,
    blue_gain: float = 1.0,
) -> Pixels:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"RGB Gain requires an RGB image, received {pixels.shape}")
    gains = np.asarray((red_gain, green_gain, blue_gain), dtype=np.float32)[:, None, None]
    return np.asarray(pixels * gains, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    require_debayered(header)
    result = process(pixels, ctx[RED_GAIN], ctx[GREEN_GAIN], ctx[BLUE_GAIN])
    ctx.checkpoint()
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoRGBGain",
    title=Text("RGB Gain", "RGB 增益"),
    category=Text("Color Calibration", "色彩校正"),
    description=Text(
        "Multiply red, green, and blue channels by independent gains.",
        "分别按增益缩放红、绿、蓝通道。",
    ),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(RED_GAIN, GREEN_GAIN, BLUE_GAIN),
    components=(
        Slider(RED_GAIN),
        Slider(GREEN_GAIN),
        Slider(BLUE_GAIN),
        VIEW,
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
