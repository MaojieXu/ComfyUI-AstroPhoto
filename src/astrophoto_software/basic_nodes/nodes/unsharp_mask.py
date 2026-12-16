"""Unsharp Mask for FITS images."""

from .imaging import image_node, number


def process(x, scale, radius, amount, threshold):
    """Unsharp Mask with spatial arguments in original pixels."""
    import numpy as np
    from scipy.ndimage import gaussian_filter

    delta = x - gaussian_filter(x, radius * scale, axes=(-2, -1))
    return x + np.where(np.abs(delta) > threshold, amount * delta, 0)


NODE = image_node(
    "Unsharp Mask",
    "反锐化掩模",
    process,
    (
        number("radius", 2.0, 0.1, 10, 0.1, "半径", "Larger values affect broader structures.", "增大将影响更大结构。"),
        number("amount", 1.0, 0, 4, 0.05, "强度", "Reduce when stars show halos.", "星点出现光晕时降低。"),
        number("threshold", 0.0, 0, 1, 0.001, "阈值", "Raise to avoid sharpening noise.", "增大以减少噪声增强。"),
    ),
    preserve_gaps=True,
)
