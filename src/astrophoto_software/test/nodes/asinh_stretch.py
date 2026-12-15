"""Asinh Stretch for FITS test workflows."""

from .imaging import image_node, number


def process(x, scale, strength):
    """Asinh Stretch with spatial arguments in original pixels."""
    from astropy.visualization import AsinhStretch

    return AsinhStretch(a=1 / strength)(x, clip=True)


NODE = image_node(
    "Asinh Stretch",
    "反双曲正弦拉伸",
    "Stretch",
    process,
    (number("strength", 10.0, 0.1, 100, 0.1, "强度", "Increase to lift shadows. Use normalized input.", "提高以提亮暗部，输入需归一化。"),),
    unit=True,
)
