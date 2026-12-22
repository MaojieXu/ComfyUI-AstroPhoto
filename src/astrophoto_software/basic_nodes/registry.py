"""Publish Basic Nodes in sidebar order."""

from .nodes.background import background_extraction, background_neutralization
from .nodes.calibration import debayer, image_calibration
from .nodes.color import contrast, hue, saturation
from .nodes.color_calibration import rgb_gain, white_balance
from .nodes.detail import gaussian_denoise, median_filter, tv_denoise, unsharp_mask
from .nodes.geometry import crop
from .nodes.pixel_math import clip, image_math, merge_rgb, pixel_math, split_rgb, threshold_mask
from .nodes.registration import star_alignment
from .nodes.stacking import image_stack
from .nodes.stretch import asinh_stretch, auto_stretch, gamma_stretch, linear_stretch, log_stretch

NODES = (
    image_calibration.NODE,
    debayer.NODE,
    star_alignment.NODE,
    image_stack.NODE,
    crop.NODE,
    background_extraction.NODE,
    background_neutralization.NODE,
    white_balance.NODE,
    rgb_gain.NODE,
    gaussian_denoise.NODE,
    tv_denoise.NODE,
    median_filter.NODE,
    unsharp_mask.NODE,
    linear_stretch.NODE,
    asinh_stretch.NODE,
    gamma_stretch.NODE,
    log_stretch.NODE,
    auto_stretch.NODE,
    saturation.NODE,
    hue.NODE,
    contrast.NODE,
    split_rgb.NODE,
    merge_rgb.NODE,
    image_math.NODE,
    pixel_math.NODE,
    clip.NODE,
    threshold_mask.NODE,
)
