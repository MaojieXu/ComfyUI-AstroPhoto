"""Explicit allowlist of AstroPhoto's public Siril business nodes."""

from functools import cache

from .autostretch import DEFINITION as AUTOSTRETCH
from .asinh import DEFINITION as ASINH
from .auto_ghs import DEFINITION as AUTO_GHS
from .clahe import DEFINITION as CLAHE
from .background import DEFINITION as BACKGROUND
from .bad_pixels import DEFINITION as REPAIR
from .binning import DEFINITION as BINNING
from .calibration import DEFINITION as CALIBRATION
from .ccm import DEFINITION as COLOR_MATRIX
from .color_split import DEFINITION as COLOR_SPLIT
from .split_cfa import DEFINITION as SPLIT_CFA
from .spcc import DEFINITION as SPCC
from .cropping import DEFINITION as CROP
from .flat import DEFINITION as GREY_FLAT
from .green_reduction import DEFINITION as GREEN_REDUCTION
from .ght import DEFINITION as GHT
from .midtones import DEFINITION as MIDTONES
from .linear_matching import DEFINITION as LINEAR_MATCH
from .linear_stretch import DEFINITION as LINEAR_STRETCH
from .modasinh import DEFINITION as MODASINH
from .invert import DEFINITION as INVERT
from .denoise import DEFINITION as DENOISE
from .edge_preserving import DEFINITION as EPF
from .banding import DEFINITION as BANDING
from .median_filter import DEFINITION as MEDIAN_FILTER
from .purple_reduction import DEFINITION as PURPLE_REDUCTION
from .gaussian_blur import DEFINITION as GAUSSIAN_BLUR
from .wavelet_extract import DEFINITION as WAVELET_EXTRACT
from .wavelet_adjust import DEFINITION as WAVELET_ADJUST
from .rgradient import DEFINITION as RGRADIENT
from .unsharp import DEFINITION as UNSHARP
from .wiener import DEFINITION as WIENER
from .split_bregman import DEFINITION as SPLIT_BREGMAN
from .psf_generation import DEFINITION as PSF_GENERATION
from .synthstar import DEFINITION as SYNTHSTAR
from .richardson_lucy import DEFINITION as RICHARDSON_LUCY
from .star_separation import DEFINITION as STAR_SEPARATION
from .unclip_stars import DEFINITION as UNCLIP_STARS
from .background_statistics import DEFINITION as BACKGROUND_STATISTICS
from .center_of_gravity import DEFINITION as CENTER_OF_GRAVITY
from .entropy import DEFINITION as ENTROPY
from .star_psf_measurement import DEFINITION as STAR_PSF
from .arithmetic import DEFINITION as ARITHMETIC
from .wcs_edit import DEFINITION as WCS_EDIT
from .platesolving import DEFINITION as PLATE_SOLVING
from .light_curve import DEFINITION as LIGHT_CURVE
from .fourier import DEFINITION as FOURIER
from .region_fill import DEFINITION as REGION_FILL
from .pixel_limits import DEFINITION as PIXEL_LIMITS
from .replace_nonpositive import DEFINITION as REPLACE_NONPOSITIVE
from .pixel_thresholds import DEFINITION as PIXEL_THRESHOLDS
from .image_export import DEFINITION as IMAGE_EXPORT
from .extract_green import DEFINITION as EXTRACT_GREEN
from .extract_ha import DEFINITION as EXTRACT_HA
from .extract_haoiii import DEFINITION as EXTRACT_HAOIII
from .flip import DEFINITION as FLIP
from .icc import DEFINITION as ICC
from .pcc import DEFINITION as PCC
from .merge_cfa import DEFINITION as MERGE_CFA
from .registration import DEFINITION as REGISTRATION
from .rgb_composition import DEFINITION as RGB_COMPOSITION
from .resampling import DEFINITION as RESAMPLE
from .rotate import DEFINITION as ROTATE
from .saturation import DEFINITION as SATURATION
from .stacking import DEFINITION as STACKING
from .xtrans import DEFINITION as XTRANS

NODE_DEFINITIONS = (AUTOSTRETCH, ASINH, AUTO_GHS, CLAHE, GHT, MIDTONES, LINEAR_MATCH, LINEAR_STRETCH, MODASINH, INVERT, DENOISE, EPF, BANDING, MEDIAN_FILTER, PURPLE_REDUCTION, GAUSSIAN_BLUR, WAVELET_EXTRACT, WAVELET_ADJUST, RGRADIENT, UNSHARP, WIENER, SPLIT_BREGMAN, PSF_GENERATION, SYNTHSTAR, RICHARDSON_LUCY, STAR_SEPARATION, UNCLIP_STARS, BACKGROUND_STATISTICS, CENTER_OF_GRAVITY, ENTROPY, STAR_PSF, ARITHMETIC, WCS_EDIT, PLATE_SOLVING, LIGHT_CURVE, FOURIER, REGION_FILL, PIXEL_LIMITS, REPLACE_NONPOSITIVE, PIXEL_THRESHOLDS, IMAGE_EXPORT, BACKGROUND, BINNING, CROP, XTRANS, GREY_FLAT, REGISTRATION, STACKING, REPAIR, CALIBRATION, FLIP, ROTATE, RESAMPLE, EXTRACT_GREEN, EXTRACT_HA, EXTRACT_HAOIII, ICC, MERGE_CFA, SPLIT_CFA, PCC, SPCC, GREEN_REDUCTION, RGB_COMPOSITION, SATURATION, COLOR_MATRIX, COLOR_SPLIT)


@cache
def node_types():
    # V3 caches each concrete class's Schema.
    return tuple(definition.load() for definition in NODE_DEFINITIONS)
