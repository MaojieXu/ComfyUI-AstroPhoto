"""Contrast for FITS test workflows."""

from .imaging import image_node, number


def process(x, scale, contrast, pivot):
    """Contrast with spatial arguments in original pixels."""
    return (x - pivot) * contrast + pivot


NODE = image_node(
    "Contrast",
    "对比度",
    "Color",
    process,
    (
        number("contrast", 1.0, 0, 3, 0.05, "对比度", "Increase separation around pivot.", "增大支点两侧亮度差。"),
        number("pivot", 0.5, 0.0, 1, 0.01, "支点", "Brightness that stays unchanged.", "保持不变的亮度。"),
    ),
)
