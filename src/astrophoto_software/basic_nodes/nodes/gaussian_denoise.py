"""Gaussian Denoise for FITS images."""

from .imaging import image_node, number


def process(x, scale, sigma, strength):
    """Gaussian Denoise with spatial arguments in original pixels."""
    from scipy.ndimage import gaussian_filter

    if not strength:
        return x
    return x + strength * (gaussian_filter(x, sigma * scale, axes=(-2, -1)) - x)


NODE = image_node(
    "Gaussian Denoise",
    "高斯降噪",
    process,
    (
        number("sigma", 1.5, 0.1, 10.0, 0.1, "半径", "Larger values affect broader structures.", "增大将影响更大结构。"),
        number("strength", 0.5, 0.0, 1, 0.05, "强度", "Zero preserves input, one fully smooths.", "零保留原图，一使用完整滤波结果。"),
    ),
    preserve_gaps=True,
)
