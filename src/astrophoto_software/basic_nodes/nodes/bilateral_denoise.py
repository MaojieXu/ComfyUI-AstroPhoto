"""Bilateral Denoise for FITS images."""

from .imaging import image_node, number


def process(x, scale, sigma_color, sigma_spatial, strength):
    """Bilateral Denoise with spatial arguments in original pixels."""
    import numpy as np
    from skimage.restoration import denoise_bilateral

    if not strength:
        return x

    def smooth(plane):
        return denoise_bilateral(plane, sigma_color=sigma_color, sigma_spatial=sigma_spatial * scale, mode="reflect")

    filtered = smooth(x) if x.ndim == 2 else np.stack([smooth(c) for c in x])
    return x + strength * (filtered - x)


NODE = image_node(
    "Bilateral Denoise",
    "双边滤波降噪",
    process,
    (
        number(
            "sigma_color",
            0.05,
            0.001,
            1.0,
            0.001,
            "色差尺度",
            "Lower to preserve edges in normalized input.",
            "降低以保留归一化输入的边缘。",
        ),
        number("sigma_spatial", 2.0, 0.1, 10, 0.1, "半径", "Larger values affect broader structures.", "增大将影响更大结构。"),
        number("strength", 0.5, 0.0, 1, 0.05, "强度", "Zero preserves input, one fully smooths.", "零保留原图，一使用完整滤波结果。"),
    ),
    preserve_gaps=True,
)
