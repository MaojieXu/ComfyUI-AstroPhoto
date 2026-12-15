"""Fit per-channel polynomial sky models from automatic or manual samples."""

from astrophoto.workflow import Parameter

from .imaging import image_node, number


def extract(image, scale, sample_points, grid_size, sample_radius, degree, rejection_sigma, strength, preserve_background=True):
    """Estimate a smooth sky on normalized pixel coordinates."""
    import numpy as np

    h, w = image.shape[-2:]
    if not sample_points:
        margin = min(round(sample_radius * scale), min(h, w) // 4)
        xs = np.unique(np.linspace(margin, w - 1 - margin, grid_size).round().astype(int))
        ys = np.unique(np.linspace(margin, h - 1 - margin, grid_size).round().astype(int))
        sample_points = [(x, y) for y in ys for x in xs]
    if any(not (0 <= x < w and 0 <= y < h) for x, y in sample_points):
        raise ValueError(f"Background Extraction sample outside {w}x{h}")
    r = min(max(1, round(sample_radius * scale)), min(h, w) // 4)
    xaxis = np.linspace(-1, 1, w)
    yaxis = np.linspace(-1, 1, h)
    powers = [(i, j) for i in range(degree + 1) for j in range(degree + 1 - i)]
    design = np.array([[xaxis[x] ** i * yaxis[y] ** j for i, j in powers] for x, y in sample_points])
    background = np.empty_like(image)
    for plane, model in zip(image.reshape(-1, h, w), background.reshape(-1, h, w), strict=True):
        values = np.array([np.nanmedian(plane[max(0, y - r) : y + r + 1, max(0, x - r) : x + r + 1]) for x, y in sample_points])
        valid = np.isfinite(values)
        for iteration in range(4):
            coeff, _, rank, _ = np.linalg.lstsq(design[valid], values[valid], rcond=None)
            if rank < len(powers):
                raise ValueError(f"Background Extraction degree {degree} needs {len(powers)} independent samples, got rank {rank}")
            residual = values - design @ coeff
            center = np.median(residual[valid])
            error = np.abs(residual - center)
            sigma = 1.4826 * np.median(error[valid])
            if iteration == 3 or sigma <= np.finfo(np.float32).eps * np.max(np.abs(values[valid])):
                break
            keep = valid & (error <= sigma * rejection_sigma)
            if np.array_equal(keep, valid) or keep.sum() < len(powers):
                break
            valid = keep
        matrix = np.zeros((degree + 1, degree + 1))
        for term, value in zip(powers, coeff, strict=True):
            matrix[term] = value
        model[:] = np.polynomial.polynomial.polygrid2d(yaxis, xaxis, matrix.T)
    # Keep the model output intact. Only the correction changes, independently per plane.
    correction = background
    if preserve_background:
        correction = background - np.median(background, axis=(-2, -1), keepdims=True)
    return image - strength * correction, background


NODE = image_node(
    "Background Extraction",
    "背景提取",
    "Background",
    extract,
    (
        number("grid_size", 12, 3, 48, 1, "网格密度", "Samples per axis when no points selected.", "未选点时每轴取样数量。"),
        number("sample_radius", 8, 1, 64, 1, "采样半径", "Increase for noisy backgrounds.", "背景噪声较大时增大。"),
        number("degree", 2, 1, 3, 1, "阶数", "Lower to avoid fitting nebulosity.", "降低以避免拟合星云。"),
        number("rejection_sigma", 2.5, 1, 8, 0.1, "剔除阈值", "Lower to reject more outliers.", "降低以排除更多离群点。"),
        number("strength", 1.0, 0, 1, 0.05, "扣除强度", "Reduce if faint structures disappear.", "暗部结构消失时降低。"),
        (
            Parameter("preserve_background", "Boolean", default=True, display_name="Preserve Background",
                      description="Keep the median sky level of each channel when subtracting the gradient.",
                      tuning=("Disable to subtract the full model, including the sky level.",)),
            {
                "preserve_background": "保留背景亮度",
                "preserve_background.description": "扣除背景梯度时，保留各通道背景模型的中值。",
                "preserve_background.tuning": ("关闭后连同背景亮度一起扣除，共用拉伸曲线时暗部可能变黑。",),
            },
        ),
    ),
    samples=True,
    auxiliary=("background", "背景模型"),
)
