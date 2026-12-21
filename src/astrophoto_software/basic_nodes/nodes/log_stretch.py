"""Log Stretch for FITS images."""

from ..environment import Pixels
from .transform import image_node, number


def process(x: Pixels, strength: float) -> Pixels:
    from astropy.visualization import LogStretch

    from collections.abc import Callable

    build: Callable[..., Callable[..., Pixels]] = LogStretch
    return build(a=strength)(x, clip=True)


NODE = image_node(
    "Log Stretch",
    "对数拉伸",
    process,
    (number("strength", 10.0, 0.1, 100, 0.1, "强度", "Increase to lift shadows. Use normalized input.", "提高以提亮暗部，输入需归一化。"),),
    display_range=(0.0, 1.0),
)
