"""Median Denoise for FITS images."""

from .imaging import image_node, number


def process(x, scale, radius, strength):
    """Median Denoise with spatial arguments in original pixels."""
    from scipy.ndimage import median_filter

    if not strength:
        return x
    return x + strength * (median_filter(x, size=2 * max(1, round(radius * scale)) + 1, axes=(-2, -1)) - x)


NODE = image_node(
    "Median Denoise",
    "中值降噪",
    process,
    (
        number("radius", 1, 1, 6, 1, "半径", "Larger values affect broader structures.", "增大将影响更大结构。"),
        number("strength", 0.5, 0.0, 1, 0.05, "强度", "Zero preserves input, one fully smooths.", "零保留原图，一使用完整滤波结果。"),
    ),
    preserve_gaps=True,
)
