"""Apply independent channel gains to RGB FITS images."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text, Toggle

from ... import normalization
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
PRESERVE_LUMINOSITY = Parameter.boolean(
    "preserve_luminosity",
    label=Text("Preserve Luminosity", "保持亮度"),
    default=False,
    description=Text(
        "Keep the original weighted luminance after applying channel gains.",
        "应用通道增益后保持原始加权亮度。",
    ),
)
HIGHLIGHT_PROTECTION = Parameter.float(
    "highlight_protection",
    label=Text("Highlight Protection", "高光保护"),
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.01,
    description=Text(
        "Attenuate balance changes near the brightest input levels.",
        "减弱最亮输入附近的色彩平衡调整。",
    ),
)


def process(
    pixels: Pixels,
    red_gain: float,
    green_gain: float,
    blue_gain: float,
    *,
    preserve_luminosity: bool = False,
    highlight_protection: float = 0.0,
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"Expected three RGB planes, received {pixels.shape}")
    gains = np.asarray([red_gain, green_gain, blue_gain], dtype=pixels.dtype)[:, None, None]
    adjusted = pixels * gains
    if not preserve_luminosity and not highlight_protection:
        return np.asarray(adjusted, dtype=np.float32)
    luminance = pixels[0] * 0.2126 + pixels[1] * 0.7152 + pixels[2] * 0.0722
    if preserve_luminosity:
        adjusted_luminance = adjusted[0] * 0.2126 + adjusted[1] * 0.7152 + adjusted[2] * 0.0722
        adjusted = adjusted + (luminance - adjusted_luminance)
    if highlight_protection:
        low, high = input_range
        relative = np.clip((luminance - low) / (high - low), 0.0, 1.0)
        keep = 1.0 - highlight_protection * relative**2
        adjusted = pixels + keep * (adjusted - pixels)
    return np.asarray(adjusted, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    input_range = normalization.image_range(ctx, IMAGE, pixels)
    result = process(
        pixels,
        ctx[RED_GAIN],
        ctx[GREEN_GAIN],
        ctx[BLUE_GAIN],
        preserve_luminosity=ctx[PRESERVE_LUMINOSITY],
        highlight_protection=ctx[HIGHLIGHT_PROTECTION],
        input_range=input_range,
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoColorBalance",
    title=Text("Color Balance", "色彩平衡"),
    category=Text("Color", "色彩处理"),
    description=Text("Color Balance on FITS data.", "色彩平衡"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(RED_GAIN, GREEN_GAIN, BLUE_GAIN, PRESERVE_LUMINOSITY, HIGHLIGHT_PROTECTION),
    components=(
        Slider(RED_GAIN),
        Slider(GREEN_GAIN),
        Slider(BLUE_GAIN),
        Toggle(PRESERVE_LUMINOSITY),
        Slider(HIGHLIGHT_PROTECTION, advanced=True),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
