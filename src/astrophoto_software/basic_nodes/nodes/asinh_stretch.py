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
        "Increase to brighten faint details. Use input normalized to [0, 1].",
        "增大强度可提亮暗部细节。输入像素需归一化到 [0, 1]。",
    ),
)


def process(x: Pixels, strength: float) -> Pixels:
    from astropy.visualization import AsinhStretch

    from collections.abc import Callable

    build: Callable[..., Callable[..., Pixels]] = AsinhStretch
    return build(a=1 / strength)(x, clip=True)


NODE = image_node(
    "Asinh Stretch",
    "反双曲正弦拉伸",
    process,
    (STRENGTH,),
    display_range=(0.0, 1.0),
)
