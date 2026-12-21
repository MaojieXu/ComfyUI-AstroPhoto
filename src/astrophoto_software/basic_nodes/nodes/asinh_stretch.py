"""Asinh Stretch for FITS images."""

from astrophoto.node_sdk import Parameter, Text

from ..environment import Pixels
from .transform import image_node


STRENGTH = Parameter.float(
    "strength",
    label=Text("Stretch Strength", "拉伸强度"),
    default=10.0,
    min=0.1,
    max=100.0,
    step=0.1,
    description=Text(
        "Increase to brighten faint details. Input pixels are normalized to [0, 1] before stretching.",
        "增大强度可提亮暗部细节。拉伸前会将输入像素归一化到 [0, 1]。",
    ),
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
MIDTONE = Parameter.float(
    "midtone",
    label=Text("Midtone", "中间调"),
    default=0.5,
    min=0.01,
    max=0.99,
    step=0.01,
    description=Text(
        "Lower to brighten the processed image. 0.50 leaves the asinh result unchanged.",
        "降低中间调可提亮处理结果。0.50 保持反双曲正弦拉伸的原有亮度。",
    ),
)


def process(
    x: Pixels,
    strength: float,
    *,
    black_point: float = 0.0,
    midtone: float = 0.5,
    input_range: tuple[float, float] = (0.0, 1.0),
) -> Pixels:
    from astropy.visualization import AsinhStretch

    from collections.abc import Callable

    build: Callable[..., Callable[..., Pixels]] = AsinhStretch
    low, high = input_range
    black = low + black_point * (high - low)
    unit = x if (black, high) == (0.0, 1.0) else (x - black) / (high - black)
    stretched = build(a=1 / strength)(unit, clip=True)
    if midtone == 0.5:
        return stretched
    return (1 - midtone) * stretched / (midtone + (1 - 2 * midtone) * stretched)


NODE = image_node(
    "Asinh Stretch",
    "反双曲正弦拉伸",
    process,
    (STRENGTH, BLACK_POINT, MIDTONE),
    display_range=(0.0, 1.0),
    pass_input_range=True,
)
