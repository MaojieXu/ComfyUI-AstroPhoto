"""Define the basic node catalog in display order."""

from dataclasses import replace

from .nodes import (
    add, average, merge_rgb, multiply, result, spatial, split_planes, threshold,
    star_alignment, median_stack, sigma_stack, background_extraction,
    linear_stretch, asinh_stretch, log_stretch, gamma_stretch,
    color_balance, saturation, contrast,
    gaussian_denoise, median_denoise, bilateral_denoise, unsharp_mask,
)

NAME = ("Basic Nodes", "基础节点")

# Each group declares its English path segment, Chinese label and ordered nodes.
GROUPS = (
    ("Geometry", "几何变换", (spatial.CROP,)),
    ("Registration", "配准", (star_alignment.NODE,)),
    ("Integration", "叠加", (average.NODE, median_stack.NODE, sigma_stack.NODE)),
    ("Background", "背景处理", (
        background_extraction.NODE, spatial.SUBTRACT_POINT_MEAN, spatial.SUBTRACT_REGION_MEAN,
    )),
    ("Channels", "通道", (split_planes.NODE, merge_rgb.NODE)),
    ("Pixel Math", "像素运算", (multiply.NODE, add.NODE, threshold.NODE)),
    ("Stretch", "拉伸", (linear_stretch.NODE, asinh_stretch.NODE, log_stretch.NODE, gamma_stretch.NODE)),
    ("Color", "色彩", (color_balance.NODE, saturation.NODE, contrast.NODE)),
    ("Denoise", "降噪", (gaussian_denoise.NODE, median_denoise.NODE, bilateral_denoise.NODE)),
    ("Detail", "细节", (unsharp_mask.NODE,)),
    ("Output", "输出", (result.NODE,)),
)

NODES = tuple(
    replace(node, category=f"AstroPhoto/{NAME[0]}/{group}")
    for group, _, nodes in GROUPS
    for node in nodes
)
