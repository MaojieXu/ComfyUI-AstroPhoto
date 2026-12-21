"""Adjust FITS contrast around a relative or physical brightness pivot."""

import numpy as np

from astrophoto.node_sdk import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    NumberField,
    Output,
    Parameter,
    Preview,
    Select,
    Slider,
    Text,
)

from ... import normalization
from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

CONTRAST = Parameter.float(
    "contrast",
    label=Text("Contrast", "对比度"),
    default=1.0,
    min=0.0,
    max=3.0,
    step=0.05,
    description=Text("Increase separation around the pivot.", "增大支点两侧亮度差。"),
)
PIVOT = Parameter.float(
    "pivot",
    label=Text("Pivot", "支点"),
    default=0.5,
    min=0.0,
    max=1.0,
    step=0.01,
    description=Text(
        "Relative pivot position within the image range; zero is dark and one is bright.",
        "图像范围内的相对支点位置；0 为最暗，1 为最亮。",
    ),
)
PIVOT_MODE = Parameter.choice(
    "pivot_mode",
    label=Text("Pivot Mode", "支点模式"),
    default="relative",
    options=("relative", "physical"),
    description=Text(
        "Interpret the pivot as a fraction of the image range or as a physical pixel value.",
        "将支点解释为图像范围内的相对位置或物理像素值。",
    ),
)
PHYSICAL_PIVOT = Parameter.float(
    "physical_pivot",
    label=Text("Physical Pivot", "物理支点"),
    default=0.5,
    step=0.01,
    description=Text(
        "Raw pixel value that stays unchanged in physical pivot mode.",
        "物理支点模式下保持不变的原始像素值。",
    ),
)
SHADOW_PROTECTION = Parameter.float(
    "shadow_protection",
    label=Text("Shadow Protection", "暗部保护"),
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.01,
    description=Text(
        "Attenuate adjustments near the darkest input levels to preserve shadow detail.",
        "减弱最暗输入附近的调整，以保留暗部细节。",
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
        "Attenuate adjustments near the brightest input levels to preserve highlight detail.",
        "减弱最亮输入附近的调整，以保留高光细节。",
    ),
)


def process(
    pixels: Pixels,
    contrast: float,
    pivot: float,
    *,
    pivot_mode: str = "relative",
    physical_pivot: float = 0.5,
    shadow_protection: float = 0.0,
    highlight_protection: float = 0.0,
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    if pivot_mode == "relative":
        resolved_pivot = normalization.relative_value(pivot, input_range)
    elif pivot_mode == "physical":
        resolved_pivot = physical_pivot
    else:
        raise ValueError(f"Contrast received unknown pivot mode: {pivot_mode}")

    adjusted = (pixels - resolved_pivot) * contrast + resolved_pivot
    if shadow_protection or highlight_protection:
        low, high = input_range
        relative = np.clip((pixels - low) / (high - low), 0.0, 1.0)
        keep = np.ones_like(relative)
        if shadow_protection:
            keep *= 1.0 - shadow_protection * (1.0 - relative) ** 2
        if highlight_protection:
            keep *= 1.0 - highlight_protection * relative**2
        adjusted = pixels + keep * (adjusted - pixels)
    return np.asarray(adjusted, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    input_range = normalization.image_range(ctx, IMAGE, pixels)
    result = process(
        pixels,
        ctx[CONTRAST],
        ctx[PIVOT],
        pivot_mode=ctx[PIVOT_MODE],
        physical_pivot=ctx[PHYSICAL_PIVOT],
        shadow_protection=ctx[SHADOW_PROTECTION],
        highlight_protection=ctx[HIGHLIGHT_PROTECTION],
        input_range=input_range,
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoContrast",
    title=Text("Contrast", "对比度"),
    category=Text("Color", "色彩处理"),
    description=Text("Contrast on FITS data.", "对比度"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(CONTRAST, PIVOT, PIVOT_MODE, PHYSICAL_PIVOT, SHADOW_PROTECTION, HIGHLIGHT_PROTECTION),
    components=(
        Slider(CONTRAST),
        Slider(PIVOT, visible_when=(PIVOT_MODE, ("relative",))),
        Select(PIVOT_MODE, labels=(Text("Relative", "相对值"), Text("Physical", "物理值")), segmented=True),
        NumberField(PHYSICAL_PIVOT, visible_when=(PIVOT_MODE, ("physical",))),
        Slider(SHADOW_PROTECTION, advanced=True),
        Slider(HIGHLIGHT_PROTECTION, advanced=True),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE),
    backend=execute,
)
