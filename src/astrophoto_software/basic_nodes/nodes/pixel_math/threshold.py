"""Threshold a FITS image and optionally retain passing values."""

import numpy as np

from astrophoto.node_sdk import (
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
    Toggle,
)

from ... import normalization
from ...environment import Pixels

IMAGE = Input.image("image", label=Text("Image", "图像"))
LEVEL = Parameter.float(
    "level",
    label=Text("Level", "阈值"),
    default=0.5,
    min=0.0,
    max=1.0,
    step=0.01,
    description=Text("Select pixels above this relative level from zero to one.", "选择高于该相对阈值的像素，范围为 0 至 1。"),
)
MODE = Parameter.choice(
    "mode",
    label=Text("Mode", "模式"),
    default="binary",
    options=("binary", "keep"),
    description=Text("Write a binary mask or keep passing pixel values.", "输出二值掩膜或保留通过筛选的像素值。"),
)
INCLUSIVE = Parameter.boolean(
    "inclusive",
    label=Text("Inclusive", "包含等于阈值的像素"),
    default=True,
    description=Text("Include pixels equal to the threshold.", "包含等于阈值的像素。"),
)
UNITS = Parameter.choice(
    "units",
    label=Text("Units", "单位"),
    default="relative",
    options=("relative", "physical"),
    description=Text(
        "Interpret the threshold relative to the image range or directly in physical pixel units.",
        "按图像范围的相对值或物理像素单位解释阈值。",
    ),
)
PHYSICAL_LEVEL = Parameter.float(
    "physical_level",
    label=Text("Physical Level", "物理阈值"),
    default=0.0,
    step=0.01,
    description=Text("Physical pixel value used as the lower threshold.", "作为下限阈值的物理像素值。"),
)
USE_UPPER = Parameter.boolean(
    "use_upper",
    label=Text("Use Upper Bound", "启用上界"),
    default=False,
    description=Text("Restrict selected pixels to an upper bound.", "将选中像素限制在上界以内。"),
)
UPPER = Parameter.float(
    "upper",
    label=Text("Upper Bound", "上界"),
    default=1.0,
    step=0.01,
    description=Text("Maximum selected value in the chosen units.", "所选单位下的最大选中值。"),
)
INVERT = Parameter.boolean(
    "invert",
    label=Text("Invert", "反选"),
    default=False,
    description=Text("Select pixels outside the threshold range.", "选择阈值范围以外的像素。"),
)
RESULT = Output.image(
    "result",
    label=Text("Result", "结果"),
    display_range=lambda ctx: (0.0, 1.0) if ctx[MODE] == "binary" else None,
)


def resolve_levels(
    pixels: Pixels,
    *,
    level: float,
    units: str,
    physical_level: float,
    use_upper: bool,
    upper: float,
    input_range: tuple[float, float] | None = None,
) -> tuple[float, float | None]:
    if units == "relative":
        if use_upper and not 0.0 <= upper <= 1.0:
            raise ValueError(f"Relative upper bound must be between 0 and 1, got {upper}")
        bounds = normalization.resolve_range(pixels, input_range)
        resolved_level = normalization.relative_value(level, bounds)
        resolved_upper = normalization.relative_value(upper, bounds) if use_upper else None
    elif units == "physical":
        resolved_level = physical_level
        resolved_upper = upper if use_upper else None
    else:
        raise ValueError(f"Threshold received unknown units: {units}")
    return resolved_level, resolved_upper


def process(
    pixels: Pixels,
    level: float,
    mode: str,
    inclusive: bool,
    upper: float | None = None,
    invert: bool = False,
) -> Pixels:
    if upper is not None and level > upper:
        raise ValueError(f"Threshold lower level ({level}) must not exceed upper bound ({upper})")
    selected = pixels >= level if inclusive else pixels > level
    if upper is not None:
        selected &= pixels <= upper if inclusive else pixels < upper
    if invert:
        np.logical_not(selected, out=selected)
    valid = np.isfinite(pixels)
    selected &= valid
    result = np.where(selected | ~valid, pixels, 0.0) if mode == "keep" else selected.astype(np.float32)
    return np.asarray(result, dtype=np.float32)


def execute(ctx: NodeContext) -> None:
    pixels, header = ctx.env.load(ctx[IMAGE])
    input_range = normalization.image_range(ctx, IMAGE, pixels) if ctx[UNITS] == "relative" else None
    level, upper = resolve_levels(
        pixels,
        level=ctx[LEVEL],
        units=ctx[UNITS],
        physical_level=ctx[PHYSICAL_LEVEL],
        use_upper=ctx[USE_UPPER],
        upper=ctx[UPPER],
        input_range=input_range,
    )
    result = process(
        pixels,
        level=level,
        mode=ctx[MODE],
        inclusive=ctx[INCLUSIVE],
        upper=upper,
        invert=ctx[INVERT],
    )
    ctx.env.save(result, header, ctx.output_path(RESULT))


NODE = NodeDefinition(
    node_id="AstroPhotoThreshold",
    title=Text("Threshold", "阈值处理"),
    category=Text("Pixel Math", "像素运算"),
    description=Text("Apply a threshold to a FITS image.", "按阈值筛选图像像素。"),
    inputs=(IMAGE,),
    outputs=(RESULT,),
    parameters=(LEVEL, MODE, INCLUSIVE, UNITS, PHYSICAL_LEVEL, USE_UPPER, UPPER, INVERT),
    components=(
        Slider(LEVEL, visible_when=(UNITS, ("relative",))),
        Select(MODE, labels=(Text("Binary", "二值"), Text("Keep", "保留")), segmented=True),
        Toggle(INCLUSIVE),
        Select(UNITS, labels=(Text("Relative", "相对值"), Text("Physical", "物理值")), segmented=True),
        NumberField(PHYSICAL_LEVEL, visible_when=(UNITS, ("physical",))),
        Toggle(USE_UPPER, advanced=True),
        NumberField(UPPER, advanced=True),
        Toggle(INVERT),
        Preview(IMAGE, RESULT, default=RESULT),
    ),
    backend=execute,
)
