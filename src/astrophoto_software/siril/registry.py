"""Explicit Siril node registry."""

from astrophoto.nodes import HostNodeDefinition

from .nodes.background import (
    background_extraction,
    linear_match,
)
from .nodes.calibration import (
    bad_pixel_correction,
    flat_equalization,
    image_calibration,
    sequence_calibration,
    xtrans_correction,
)
from .nodes.channels import (
    cfa_merge,
    cfa_split,
    channel_split,
    dual_band_extraction,
    green_extraction,
    hydrogen_extraction,
    lrgb_composition,
)
from .nodes.color import (
    color_matrix,
    negative,
    purple_reduction,
    remove_green_noise,
    rgb_composition,
    saturation,
)
from .nodes.deconvolution import (
    richardson_lucy,
    split_bregman,
    wiener_filter,
)
from .nodes.detail import (
    adaptive_contrast,
    banding_correction,
    edge_filter,
    gaussian_blur,
    median_filter,
    nonlocal_denoise,
    unsharp_mask,
)
from .nodes.frequency import (
    fourier_transform,
    inverse_fourier,
    radial_gradient,
    wavelet_detail,
    wavelet_extraction,
)
from .nodes.geometry import (
    crop,
    pixel_binning,
    reflection,
    resampling,
    rotation,
)
from .nodes.pixel_math import (
    image_addition,
    image_division,
    image_multiplication,
    image_normalized_division,
    image_subtraction,
    pixel_limit,
    pixel_offset,
    region_fill,
    scalar_product,
    threshold_clip,
    zero_replacement,
)
from .nodes.registration import (
    drizzle_registration,
    image_stack,
    star_registration,
)
from .nodes.stars import (
    star_reconstruction,
    star_recovery,
)
from .nodes.stretch import (
    asinh_stretch,
    auto_stretch,
    automatic_hyperbolic_stretch,
    hyperbolic_stretch,
    linear_stretch,
    log_stretch,
    midtones_transfer,
    modified_asinh_stretch,
)

SIRIL_NODE_DEFINITIONS: tuple[HostNodeDefinition, ...] = (
    auto_stretch.SIRIL_AUTO_STRETCH_NODE_DEFINITION,
    midtones_transfer.SIRIL_MIDTONES_TRANSFER_NODE_DEFINITION,
    asinh_stretch.SIRIL_ASINH_STRETCH_NODE_DEFINITION,
    linear_stretch.SIRIL_LINEAR_STRETCH_NODE_DEFINITION,
    log_stretch.SIRIL_LOG_STRETCH_NODE_DEFINITION,
    automatic_hyperbolic_stretch.SIRIL_AUTOMATIC_HYPERBOLIC_STRETCH_NODE_DEFINITION,
    hyperbolic_stretch.SIRIL_HYPERBOLIC_STRETCH_NODE_DEFINITION,
    modified_asinh_stretch.SIRIL_MODIFIED_ASINH_STRETCH_NODE_DEFINITION,
    remove_green_noise.SIRIL_REMOVE_GREEN_NOISE_NODE_DEFINITION,
    purple_reduction.SIRIL_PURPLE_REDUCTION_NODE_DEFINITION,
    saturation.SIRIL_SATURATION_NODE_DEFINITION,
    color_matrix.SIRIL_COLOR_MATRIX_NODE_DEFINITION,
    negative.SIRIL_NEGATIVE_NODE_DEFINITION,
    gaussian_blur.SIRIL_GAUSSIAN_BLUR_NODE_DEFINITION,
    unsharp_mask.SIRIL_UNSHARP_MASK_NODE_DEFINITION,
    median_filter.SIRIL_MEDIAN_FILTER_NODE_DEFINITION,
    adaptive_contrast.SIRIL_ADAPTIVE_CONTRAST_NODE_DEFINITION,
    banding_correction.SIRIL_BANDING_CORRECTION_NODE_DEFINITION,
    nonlocal_denoise.SIRIL_NONLOCAL_DENOISE_NODE_DEFINITION,
    edge_filter.SIRIL_EDGE_FILTER_NODE_DEFINITION,
    star_recovery.SIRIL_STAR_RECOVERY_NODE_DEFINITION,
    star_reconstruction.SIRIL_STAR_RECONSTRUCTION_NODE_DEFINITION,
    crop.SIRIL_CROP_NODE_DEFINITION,
    rotation.SIRIL_ROTATION_NODE_DEFINITION,
    reflection.SIRIL_REFLECTION_NODE_DEFINITION,
    resampling.SIRIL_RESAMPLING_NODE_DEFINITION,
    pixel_binning.SIRIL_PIXEL_BINNING_NODE_DEFINITION,
    image_addition.SIRIL_IMAGE_ADDITION_NODE_DEFINITION,
    image_subtraction.SIRIL_IMAGE_SUBTRACTION_NODE_DEFINITION,
    image_multiplication.SIRIL_IMAGE_MULTIPLICATION_NODE_DEFINITION,
    image_division.SIRIL_IMAGE_DIVISION_NODE_DEFINITION,
    image_normalized_division.SIRIL_IMAGE_NORMALIZED_DIVISION_NODE_DEFINITION,
    scalar_product.SIRIL_SCALAR_PRODUCT_NODE_DEFINITION,
    pixel_offset.SIRIL_PIXEL_OFFSET_NODE_DEFINITION,
    pixel_limit.SIRIL_PIXEL_LIMIT_NODE_DEFINITION,
    zero_replacement.SIRIL_ZERO_REPLACEMENT_NODE_DEFINITION,
    threshold_clip.SIRIL_THRESHOLD_CLIP_NODE_DEFINITION,
    region_fill.SIRIL_REGION_FILL_NODE_DEFINITION,
    linear_match.SIRIL_LINEAR_MATCH_NODE_DEFINITION,
    background_extraction.SIRIL_BACKGROUND_EXTRACTION_NODE_DEFINITION,
    rgb_composition.SIRIL_RGB_COMPOSITION_NODE_DEFINITION,
    lrgb_composition.SIRIL_LRGB_COMPOSITION_NODE_DEFINITION,
    channel_split.SIRIL_CHANNEL_SPLIT_NODE_DEFINITION,
    cfa_split.SIRIL_CFA_SPLIT_NODE_DEFINITION,
    cfa_merge.SIRIL_CFA_MERGE_NODE_DEFINITION,
    green_extraction.SIRIL_GREEN_EXTRACTION_NODE_DEFINITION,
    hydrogen_extraction.SIRIL_HYDROGEN_EXTRACTION_NODE_DEFINITION,
    dual_band_extraction.SIRIL_DUAL_BAND_EXTRACTION_NODE_DEFINITION,
    image_calibration.SIRIL_IMAGE_CALIBRATION_NODE_DEFINITION,
    sequence_calibration.SIRIL_SEQUENCE_CALIBRATION_NODE_DEFINITION,
    bad_pixel_correction.SIRIL_BAD_PIXEL_CORRECTION_NODE_DEFINITION,
    flat_equalization.SIRIL_FLAT_EQUALIZATION_NODE_DEFINITION,
    xtrans_correction.SIRIL_XTRANS_CORRECTION_NODE_DEFINITION,
    star_registration.SIRIL_STAR_REGISTRATION_NODE_DEFINITION,
    drizzle_registration.SIRIL_DRIZZLE_REGISTRATION_NODE_DEFINITION,
    image_stack.SIRIL_IMAGE_STACK_NODE_DEFINITION,
    richardson_lucy.SIRIL_RICHARDSON_LUCY_NODE_DEFINITION,
    split_bregman.SIRIL_SPLIT_BREGMAN_NODE_DEFINITION,
    wiener_filter.SIRIL_WIENER_FILTER_NODE_DEFINITION,
    wavelet_detail.SIRIL_WAVELET_DETAIL_NODE_DEFINITION,
    wavelet_extraction.SIRIL_WAVELET_EXTRACTION_NODE_DEFINITION,
    fourier_transform.SIRIL_FOURIER_TRANSFORM_NODE_DEFINITION,
    inverse_fourier.SIRIL_INVERSE_FOURIER_NODE_DEFINITION,
    radial_gradient.SIRIL_RADIAL_GRADIENT_NODE_DEFINITION,
)
