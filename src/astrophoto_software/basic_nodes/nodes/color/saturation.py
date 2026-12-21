"""Change RGB saturation relative to luminance."""

import numpy as np

from astrophoto.node_sdk import Batch, Input, NodeContext, NodeDefinition, Output, Parameter, Preview, Slider, Text, Toggle

from ... import normalization
from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

SATURATION = Parameter.float(
    "saturation",
    label=Text("Saturation", "饱和度"),
    default=1.0,
    min=0.0,
    max=3.0,
    step=0.05,
    description=Text("Zero gives grayscale, one preserves color.", "零为灰度，一保持原色。"),
)
PRESERVE_LUMINOSITY = Parameter.boolean(
    "preserve_luminosity",
    label=Text("Preserve Luminosity", "保持亮度"),
    default=True,
    description=Text(
        "Keep weighted luminance fixed while changing saturation.",
        "改变饱和度时保持加权亮度不变。",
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
        "Attenuate saturation changes near the brightest input levels.",
        "减弱最亮输入附近的饱和度调整。",
    ),
)


def process(
    pixels: Pixels,
    saturation: float,
    *,
    preserve_luminosity: bool = True,
    highlight_protection: float = 0.0,
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"Expected three RGB planes, received {pixels.shape}")
    luminance = pixels[0] * 0.2126 + pixels[1] * 0.7152 + pixels[2] * 0.0722
    pivot = luminance if preserve_luminosity else np.mean(pixels, axis=0)
    adjusted = pivot + saturation * (pixels - pivot)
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
        ctx[SATURATION],
        preserve_luminosity=ctx[PRESERVE_LUMINOSITY],
        highlight_protection=ctx[HIGHLIGHT_PROTECTION],
        input_range=input_range,
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoSaturation",
    title=Text("Saturation", "饱和度"),
    category=Text("Color", "色彩处理"),
    description=Text("Saturation on FITS data.", "饱和度"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(SATURATION, PRESERVE_LUMINOSITY, HIGHLIGHT_PROTECTION),
    components=(
        Slider(SATURATION),
        Toggle(PRESERVE_LUMINOSITY),
        Slider(HIGHLIGHT_PROTECTION, advanced=True),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
