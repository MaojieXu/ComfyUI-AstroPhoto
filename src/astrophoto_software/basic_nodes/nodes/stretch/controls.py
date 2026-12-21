"""Shared stretch controls and transfer helpers."""

from math import isfinite

import numpy as np
from astrophoto.node_sdk import Parameter, Select, Text

from ...environment import Pixels

RANGE_MODE = Parameter.choice(
    "range_mode",
    label=Text("Range Mode", "范围模式"),
    default="input",
    options=("input", "minmax", "percentile", "manual"),
    description=Text(
        "Normalize using the input range, pixel extrema, percentiles, or manual bounds.",
        "按输入范围、像素极值、百分位或手动边界归一化。",
    ),
)
RANGE_CONTROL = Select(
    RANGE_MODE, advanced=True,
    labels=(Text("Input range", "输入范围"), Text("Min–max", "极值"), Text("Percentile", "百分位"), Text("Manual", "手动")),
)
PERCENTILE_LOW = Parameter.float(
    "percentile_low",
    label=Text("Low Percentile", "下百分位"),
    default=0.001,
    min=0.0,
    max=100.0,
    step=0.001,
    description=Text("Lower percentile used by percentile range mode.", "百分位范围模式使用的下百分位。"),
)
PERCENTILE_HIGH = Parameter.float(
    "percentile_high",
    label=Text("High Percentile", "上百分位"),
    default=99.999,
    min=0.0,
    max=100.0,
    step=0.001,
    description=Text("Upper percentile used by percentile range mode.", "百分位范围模式使用的上百分位。"),
)
MANUAL_LOW = Parameter.float(
    "manual_low",
    label=Text("Manual Low", "手动下界"),
    default=0.0,
    step=0.01,
    description=Text("Lower physical pixel value used by manual range mode.", "手动范围模式使用的物理像素下界。"),
)
MANUAL_HIGH = Parameter.float(
    "manual_high",
    label=Text("Manual High", "手动上界"),
    default=1.0,
    step=0.01,
    description=Text("Upper physical pixel value used by manual range mode.", "手动范围模式使用的物理像素上界。"),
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
WHITE_POINT = Parameter.float(
    "white_point",
    label=Text("White Point", "白点"),
    default=1.0,
    min=0.01,
    max=1.0,
    step=0.0001,
    description=Text(
        "Set the normalized level that maps to white before stretching.",
        "设定拉伸前映射为白色的归一化亮度。",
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
        "Lower to brighten the processed image. 0.50 leaves the stretched result unchanged.",
        "降低可提亮处理结果。0.50 保持拉伸后的亮度。",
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
        "Continuously compress highlights before clipping. Zero keeps the original hard clip.",
        "在截断前连续压缩高光。零保持原有硬截断。",
    ),
)


def remap(pixels: Pixels, black_point: float, white_point: float) -> Pixels:
    """Map normalized black and white points to zero and one without clipping."""
    low, high = float(black_point), float(white_point)
    if not (isfinite(low) and isfinite(high) and high > low):
        raise ValueError("Black and white points must be finite with white above black")
    if low == 0.0 and high == 1.0:
        return np.asarray(pixels, dtype=np.float32)
    values = np.asarray(pixels, dtype=np.float32)
    return np.asarray((values - np.float32(low)) / np.float32(high - low), dtype=np.float32)


def protect_highlights(pixels: Pixels, amount: float) -> Pixels:
    """Compress upper highlights continuously before the final clip."""
    if not (isfinite(amount) and 0.0 <= amount <= 1.0):
        raise ValueError("Highlight protection must be between 0 and 1")
    if amount == 0.0:
        return clip01(pixels)
    knee = 1.0 - amount
    result = np.maximum(pixels, np.float32(0.0))
    upper = result > knee
    if np.any(upper):
        scaled = (result[upper] - np.float32(knee)) / np.float32(amount)
        result[upper] = np.float32(knee) + np.float32(amount) * (np.float32(1.0) - np.float32(1.0) / (np.float32(1.0) + scaled))
    return np.asarray(result, dtype=np.float32)


def finish_curve(work: Pixels, protection: float, midtone: float) -> Pixels:
    """Complete the curve in its private float32 work buffer on the default path."""
    if protection:
        work = protect_highlights(work, protection)
    else:
        np.clip(work, 0.0, 1.0, out=work)
    if midtone == 0.5:
        return work
    return clip01(apply_midtone(work, midtone))


def apply_midtone(pixels: Pixels, midtone: float) -> Pixels:
    """Apply the MTF-style midtone transfer to bounded curve values."""
    if not (isfinite(midtone) and 0.0 < midtone < 1.0):
        raise ValueError("Midtone must be between 0 and 1")
    values = np.asarray(pixels, dtype=np.float32)
    if midtone == 0.5:
        return values
    return np.asarray(
        (1.0 - midtone) * values / (midtone + (1.0 - 2.0 * midtone) * values),
        dtype=np.float32,
    )


def clip01(pixels: Pixels) -> Pixels:
    return np.asarray(np.clip(pixels, 0.0, 1.0), dtype=np.float32)
