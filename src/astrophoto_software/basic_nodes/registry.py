"""Publish Basic Nodes in sidebar order."""

from .nodes.background import background_extraction, background_neutralization, subtract_point_mean, subtract_region_mean
from .nodes.calibration import image_calibration
from .nodes.color import color_balance, contrast, merge_rgb, saturation, split_planes
from .nodes.denoise import bilateral_denoise, gaussian_denoise, median_denoise
from .nodes.geometry import crop
from .nodes.pixel_math import add, average, multiply, threshold
from .nodes.registration import star_alignment
from .nodes.sharpen import unsharp_mask
from .nodes.stacking import median_stack, sigma_stack
from .nodes.stretch import asinh_stretch, gamma_stretch, linear_stretch, log_stretch

NODES = (
    add.NODE,
    multiply.NODE,
    average.NODE,
    threshold.NODE,
    linear_stretch.NODE,
    asinh_stretch.NODE,
    log_stretch.NODE,
    gamma_stretch.NODE,
    color_balance.NODE,
    contrast.NODE,
    saturation.NODE,
    merge_rgb.NODE,
    split_planes.NODE,
    crop.NODE,
    background_extraction.NODE,
    background_neutralization.NODE,
    subtract_point_mean.NODE,
    subtract_region_mean.NODE,
    gaussian_denoise.NODE,
    median_denoise.NODE,
    bilateral_denoise.NODE,
    unsharp_mask.NODE,
    star_alignment.NODE,
    median_stack.NODE,
    sigma_stack.NODE,
    image_calibration.NODE,
)
