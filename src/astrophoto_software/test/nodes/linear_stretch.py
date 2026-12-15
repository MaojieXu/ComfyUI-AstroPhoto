"""Linear Stretch for FITS test workflows."""

from .imaging import image_node, number


def process(x, scale, black, white):
    """Linear Stretch with spatial arguments in original pixels."""
    import numpy as np

    if white <= black:
        raise ValueError(f"Linear Stretch requires white ({white}) above black ({black})")
    return np.clip((x - black) / (white - black), 0, 1)


NODE = image_node(
    "Linear Stretch",
    "线性拉伸",
    "Stretch",
    process,
    (
        number("black", 0.0, None, None, 0.01, "黑场", "Lower to preserve shadows.", "降低以保留暗部。"),
        number("white", 1.0, None, None, 0.01, "白场", "Raise to preserve highlights.", "提高以保留高光。"),
    ),
    unit=True,
)
