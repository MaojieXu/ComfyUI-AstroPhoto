"""Saturation for FITS test workflows."""

from .imaging import image_node, number


def process(x, scale, saturation):
    """Saturation with spatial arguments in original pixels."""

    if x.ndim != 3 or x.shape[0] != 3:
        raise ValueError(f"Expected three RGB planes, received {x.shape}")
    ys = x[0] * 0.2126 + x[1] * 0.7152 + x[2] * 0.0722
    return ys + saturation * (x - ys)


NODE = image_node(
    "Saturation",
    "饱和度",
    "Color",
    process,
    (number("saturation", 1.0, 0, 3, 0.05, "饱和度", "Zero gives grayscale, one preserves color.", "零为灰度，一保持原色。"),),
)
