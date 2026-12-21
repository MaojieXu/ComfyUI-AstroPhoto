"""Gamma Stretch for FITS images."""

from ..environment import Pixels
from .transform import image_node, number


def process(x: Pixels, gamma: float) -> Pixels:
    from astropy.visualization import PowerStretch

    from collections.abc import Callable

    build: Callable[..., Callable[..., Pixels]] = PowerStretch
    return build(a=1 / gamma)(x, clip=True)


NODE = image_node(
    "Gamma Stretch",
    "伽马拉伸",
    process,
    (number("gamma", 2.2, 0.1, 5.0, 0.1, "伽马", "Increase to lift shadows. Use normalized input.", "提高以提亮暗部，输入需归一化。"),),
    display_range=(0.0, 1.0),
)
