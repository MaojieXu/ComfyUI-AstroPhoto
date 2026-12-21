"""Unsharp mask for FITS images."""

from importlib import import_module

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

from ...environment import Pixels
from ...normalization import image_range, relative_value

IMAGE = Input.image("image", label=Text("Image", "图像"))
RESULT = Output.image("result", label=Text("Result", "结果"))

RADIUS = Parameter.float(
    "radius",
    label=Text("Radius", "半径"),
    default=2.0,
    min=0.1,
    max=10.0,
    step=0.1,
    description=Text("Larger values affect broader structures.", "增大将影响更大结构。"),
)
AMOUNT = Parameter.float(
    "amount",
    label=Text("Amount", "强度"),
    default=1.0,
    min=0.0,
    max=4.0,
    step=0.05,
    description=Text("Reduce when stars show halos.", "星点出现光晕时降低。"),
)
THRESHOLD = Parameter.float(
    "threshold",
    label=Text("Threshold", "阈值"),
    default=0.0,
    min=0.0,
    step=0.001,
    description=Text(
        "Raise to avoid sharpening noise. Relative mode scales this value by the input range.",
        "增大以减少噪声增强。相对模式按输入范围缩放该值。",
    ),
)
THRESHOLD_UNIT = Parameter.choice(
    "threshold_unit",
    label=Text("Threshold Unit", "阈值单位"),
    default="relative",
    options=("relative", "physical"),
    description=Text(
        "Interpret the threshold relative to the input range or in source pixel units.",
        "将阈值按输入范围比例或源像素单位解释。",
    ),
)
SHADOW_PROTECTION = Parameter.float(
    "shadow_protection",
    label=Text("Shadow Protection", "暗部保护"),
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.05,
    description=Text(
        "Increase to reduce sharpening in darker tones. Zero disables protection.",
        "增大可减弱较暗区域的锐化。零关闭保护。",
    ),
)
HIGHLIGHT_PROTECTION = Parameter.float(
    "highlight_protection",
    label=Text("Highlight Protection", "亮部保护"),
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.05,
    description=Text(
        "Increase to reduce sharpening in brighter tones. Zero disables protection.",
        "增大可减弱较亮区域的锐化。零关闭保护。",
    ),
)
MAX_CORRECTION = Parameter.float(
    "max_correction",
    label=Text("Maximum Correction", "修正上限"),
    default=0.0,
    min=0.0,
    max=1.0,
    step=0.01,
    description=Text(
        "Limit each pixel correction to this fraction of the input range. Zero leaves correction uncapped.",
        "将每个像素的修正限制在输入范围的该比例内。零不限制修正。",
    ),
)


def process(
    pixels: Pixels,
    scale: float,
    radius: float,
    amount: float,
    threshold: float,
    *,
    threshold_unit: str = "relative",
    shadow_protection: float = 0.0,
    highlight_protection: float = 0.0,
    max_correction: float = 0.0,
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    gaussian_filter = import_module("scipy.ndimage").gaussian_filter
    blurred = np.asarray(gaussian_filter(pixels, radius * scale, axes=(-2, -1)), dtype=np.float32)
    delta = pixels - blurred
    if threshold_unit == "relative":
        cutoff = relative_value(threshold, input_range, delta=True)
    elif threshold_unit == "physical":
        cutoff = threshold
    else:
        raise ValueError(f"Unsupported threshold unit: {threshold_unit}")
    correction = np.where(np.abs(delta) > cutoff, amount * delta, 0.0)
    if shadow_protection or highlight_protection:
        low, high = input_range
        level = np.clip((pixels - low) / (high - low), 0.0, 1.0)
        protection = (1.0 - shadow_protection * (1.0 - level)) * (1.0 - highlight_protection * level)
        correction = correction * protection
    if max_correction:
        limit = relative_value(max_correction, input_range, delta=True)
        correction = np.clip(correction, -limit, limit)
    result = pixels + correction
    return np.asarray(result, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    bounds = image_range(ctx, IMAGE, pixels)
    filled, missing = ctx.env.fill_missing(pixels)
    geometry = ctx.geometry[IMAGE]
    result = process(
        filled,
        min(geometry.scale_x, geometry.scale_y),
        ctx[RADIUS],
        ctx[AMOUNT],
        ctx[THRESHOLD],
        threshold_unit=ctx[THRESHOLD_UNIT],
        shadow_protection=ctx[SHADOW_PROTECTION],
        highlight_protection=ctx[HIGHLIGHT_PROTECTION],
        max_correction=ctx[MAX_CORRECTION],
        input_range=bounds,
    )
    result[missing] = np.nan
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoUnsharpMask",
    title=Text("Unsharp Mask", "反锐化掩模"),
    category=Text("Sharpen", "锐化"),
    description=Text("Unsharp Mask on FITS data.", "反锐化掩模"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(
        RADIUS,
        AMOUNT,
        THRESHOLD,
        THRESHOLD_UNIT,
        SHADOW_PROTECTION,
        HIGHLIGHT_PROTECTION,
        MAX_CORRECTION,
    ),
    components=(
        Slider(RADIUS),
        Slider(AMOUNT),
        NumberField(THRESHOLD),
        Select(THRESHOLD_UNIT, advanced=True, labels=(Text("Relative", "相对值"), Text("Physical", "物理值")), segmented=True),
        Slider(SHADOW_PROTECTION, advanced=True),
        Slider(HIGHLIGHT_PROTECTION, advanced=True),
        Slider(MAX_CORRECTION, advanced=True),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    execution=Batch(IMAGE, require_same_size=True),
    backend=execute,
)
