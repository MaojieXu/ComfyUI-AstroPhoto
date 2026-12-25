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

BASIC_NODE_DEFINITIONS = (
    image_calibration.IMAGE_CALIBRATION_NODE_DEFINITION,
    debayer.DEBAYER_NODE_DEFINITION,
    star_alignment.STAR_ALIGNMENT_NODE_DEFINITION,
    image_stack.IMAGE_STACK_NODE_DEFINITION,
    crop.CROP_NODE_DEFINITION,
    background_extraction.BACKGROUND_EXTRACTION_NODE_DEFINITION,
    background_neutralization.BACKGROUND_NEUTRALIZATION_NODE_DEFINITION,
    white_balance.WHITE_BALANCE_NODE_DEFINITION,
    rgb_gain.RGB_GAIN_NODE_DEFINITION,
    gaussian_denoise.GAUSSIAN_DENOISE_NODE_DEFINITION,
    tv_denoise.TV_DENOISE_NODE_DEFINITION,
    median_filter.MEDIAN_FILTER_NODE_DEFINITION,
    unsharp_mask.UNSHARP_MASK_NODE_DEFINITION,
    linear_stretch.LINEAR_STRETCH_NODE_DEFINITION,
    asinh_stretch.ASINH_STRETCH_NODE_DEFINITION,
    gamma_stretch.GAMMA_STRETCH_NODE_DEFINITION,
    log_stretch.LOG_STRETCH_NODE_DEFINITION,
    auto_stretch.AUTO_STRETCH_NODE_DEFINITION,
    saturation.SATURATION_NODE_DEFINITION,
    hue.HUE_NODE_DEFINITION,
    contrast.CONTRAST_NODE_DEFINITION,
    split_rgb.SPLIT_RGB_NODE_DEFINITION,
    merge_rgb.MERGE_RGB_NODE_DEFINITION,
    image_math.IMAGE_MATH_NODE_DEFINITION,
    pixel_math.PIXEL_MATH_NODE_DEFINITION,
    clip.CLIP_NODE_DEFINITION,
    threshold_mask.THRESHOLD_MASK_NODE_DEFINITION,
)
