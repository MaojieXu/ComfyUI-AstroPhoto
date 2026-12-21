"""Asinh Stretch for FITS images."""

from ..environment import Pixels
from .transform import image_node, number


def process(x: Pixels, strength: float) -> Pixels:
    from astropy.visualization import AsinhStretch

    from collections.abc import Callable

    build: Callable[..., Callable[..., Pixels]] = AsinhStretch
    return build(a=1 / strength)(x, clip=True)


NODE = image_node(
    "Asinh Stretch",
    "反双曲正弦拉伸",
    process,
    (number("strength", 10.0, 0.1, 100, 0.1, "强度", "Increase to lift shadows. Use normalized input.", "提高以提亮暗部，输入需归一化。"),),
    display_range=(0.0, 1.0),
)
