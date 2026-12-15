"""Register stellar patterns on a fixed reference grid."""

from .imaging import image_node, number


def align(image, header, target, reference, scale, max_control_points, detection_sigma, min_area):
    """Use one similarity transform for all color planes."""
    import astroalign as aa
    import numpy as np

    if (str(header.get("ROWORDER", "")).upper() == "TOP-DOWN") != (str(reference.get("ROWORDER", "")).upper() == "TOP-DOWN"):
        image = image[..., ::-1, :]
    if image.ndim != target.ndim:
        raise ValueError(f"Star Alignment needs matching channel counts: {image.shape} vs {target.shape}")
    source = np.moveaxis(image, 0, -1) if image.ndim == 3 else image
    fixed = np.moveaxis(target, 0, -1) if target.ndim == 3 else target
    try:
        registered, mask = aa.register(
            np.ascontiguousarray(source),
            np.ascontiguousarray(fixed),
            fill_value=np.nan,
            max_control_points=max_control_points,
            detection_sigma=detection_sigma,
            min_area=max(1, round(min_area * scale**2)),
        )
    except (ValueError, aa.MaxIterError) as exc:
        raise ValueError(f"Star Alignment failed matching stars at {detection_sigma} sigma: {exc}") from exc
    return (np.moveaxis(registered, -1, 0) if image.ndim == 3 else registered), mask


NODE = image_node(
    "Star Alignment",
    "星点对齐",
    "Registration",
    align,
    (
        number("max_control_points", 50, 3, 150, 1, "最多星点", "Raise for dense fields.", "密集星场可增加匹配点。"),
        number("detection_sigma", 5.0, 1, 20, 0.1, "检测阈值", "Lower to detect fainter stars.", "降低可检测暗星。"),
        number("min_area", 5, 1, 100, 1, "最小面积", "Raise to ignore hot pixels.", "增大以忽略热像素。"),
    ),
    align=True,
    auxiliary=("mask", "无覆盖区域"),
)
