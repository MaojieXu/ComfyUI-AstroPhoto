"""Explicit allowlist of AstroPhoto's public Siril business nodes."""

from functools import cache

from .node_definition import NodeDefinition
from .nodes.autostretch import DECLARATION as AUTOSTRETCH
from .nodes.asinh import DECLARATION as ASINH
from .nodes.auto_ghs import DEFINITION as AUTO_GHS
from .nodes.clahe import DEFINITION as CLAHE
from .nodes.background import DEFINITION as BACKGROUND
from .nodes.bad_pixels import DEFINITION as REPAIR
from .nodes.binning import DEFINITION as BINNING
from .nodes.calibration import DEFINITION as CALIBRATION
from .nodes.ccm import DEFINITION as COLOR_MATRIX
from .nodes.color_split import DEFINITION as COLOR_SPLIT
from .nodes.split_cfa import DEFINITION as SPLIT_CFA
from .nodes.spcc import DEFINITION as SPCC
from .nodes.cropping import DEFINITION as CROP
from .nodes.flat import DEFINITION as GREY_FLAT
from .nodes.green_reduction import DEFINITION as GREEN_REDUCTION
from .nodes.ght import DEFINITION as GHT
from .nodes.midtones import DEFINITION as MIDTONES
from .nodes.linear_matching import DEFINITION as LINEAR_MATCH
from .nodes.linear_stretch import DEFINITION as LINEAR_STRETCH
from .nodes.modasinh import DEFINITION as MODASINH
from .nodes.invert import DEFINITION as INVERT
from .nodes.denoise import DEFINITION as DENOISE
from .nodes.edge_preserving import DEFINITION as EPF
from .nodes.banding import DEFINITION as BANDING
from .nodes.median_filter import DEFINITION as MEDIAN_FILTER
from .nodes.purple_reduction import DEFINITION as PURPLE_REDUCTION
from .nodes.gaussian_blur import DEFINITION as GAUSSIAN_BLUR
from .nodes.wavelet_extract import DEFINITION as WAVELET_EXTRACT
from .nodes.wavelet_adjust import DEFINITION as WAVELET_ADJUST
from .nodes.rgradient import DEFINITION as RGRADIENT
from .nodes.unsharp import DEFINITION as UNSHARP
from .nodes.wiener import DEFINITION as WIENER
from .nodes.split_bregman import DEFINITION as SPLIT_BREGMAN
from .nodes.psf_generation import DEFINITION as PSF_GENERATION
from .nodes.synthstar import DEFINITION as SYNTHSTAR
from .nodes.richardson_lucy import DEFINITION as RICHARDSON_LUCY
from .nodes.star_separation import DEFINITION as STAR_SEPARATION
from .nodes.unclip_stars import DEFINITION as UNCLIP_STARS
from .nodes.background_statistics import DEFINITION as BACKGROUND_STATISTICS
from .nodes.center_of_gravity import DEFINITION as CENTER_OF_GRAVITY
from .nodes.entropy import DEFINITION as ENTROPY
from .nodes.star_psf_measurement import DEFINITION as STAR_PSF
from .nodes.arithmetic import DEFINITION as ARITHMETIC
from .nodes.wcs_edit import DEFINITION as WCS_EDIT
from .nodes.platesolving import DEFINITION as PLATE_SOLVING
from .nodes.light_curve import DEFINITION as LIGHT_CURVE
from .nodes.fourier import DEFINITION as FOURIER
from .nodes.region_fill import DEFINITION as REGION_FILL
from .nodes.pixel_limits import DEFINITION as PIXEL_LIMITS
from .nodes.replace_nonpositive import DEFINITION as REPLACE_NONPOSITIVE
from .nodes.pixel_thresholds import DEFINITION as PIXEL_THRESHOLDS
from .nodes.image_export import DEFINITION as IMAGE_EXPORT
from .nodes.extract_green import DEFINITION as EXTRACT_GREEN
from .nodes.extract_ha import DEFINITION as EXTRACT_HA
from .nodes.extract_haoiii import DEFINITION as EXTRACT_HAOIII
from .nodes.flip import DEFINITION as FLIP
from .nodes.icc import DEFINITION as ICC
from .nodes.pcc import DEFINITION as PCC
from .nodes.merge_cfa import DEFINITION as MERGE_CFA
from .nodes.registration import DEFINITION as REGISTRATION
from .nodes.rgb_composition import DEFINITION as RGB_COMPOSITION
from .nodes.resampling import DEFINITION as RESAMPLE
from .nodes.rotate import DEFINITION as ROTATE
from .nodes.saturation import DEFINITION as SATURATION
from .nodes.stacking import DEFINITION as STACKING
from .nodes.xtrans import DEFINITION as XTRANS

def _registered_declaration(command, declaration):
    def load():
        from .node import SirilNode

        return declaration.load(SirilNode)

    return NodeDefinition(
        command, declaration.node_id, declaration.locale, load,
        {"title": declaration.display_name.en, "title_zh": declaration.display_name.zh,
         "description": declaration.description.en, "description_zh": declaration.description.zh,
         "search_aliases": list(declaration.search_aliases)},
    )


NODE_DEFINITIONS = (_registered_declaration("autostretch", AUTOSTRETCH), _registered_declaration("asinh", ASINH), AUTO_GHS, CLAHE, GHT, MIDTONES, LINEAR_MATCH, LINEAR_STRETCH, MODASINH, INVERT, DENOISE, EPF, BANDING, MEDIAN_FILTER, PURPLE_REDUCTION, GAUSSIAN_BLUR, WAVELET_EXTRACT, WAVELET_ADJUST, RGRADIENT, UNSHARP, WIENER, SPLIT_BREGMAN, PSF_GENERATION, SYNTHSTAR, RICHARDSON_LUCY, STAR_SEPARATION, UNCLIP_STARS, BACKGROUND_STATISTICS, CENTER_OF_GRAVITY, ENTROPY, STAR_PSF, ARITHMETIC, WCS_EDIT, PLATE_SOLVING, LIGHT_CURVE, FOURIER, REGION_FILL, PIXEL_LIMITS, REPLACE_NONPOSITIVE, PIXEL_THRESHOLDS, IMAGE_EXPORT, BACKGROUND, BINNING, CROP, XTRANS, GREY_FLAT, REGISTRATION, STACKING, REPAIR, CALIBRATION, FLIP, ROTATE, RESAMPLE, EXTRACT_GREEN, EXTRACT_HA, EXTRACT_HAOIII, ICC, MERGE_CFA, SPLIT_CFA, PCC, SPCC, GREEN_REDUCTION, RGB_COMPOSITION, SATURATION, COLOR_MATRIX, COLOR_SPLIT)


@cache
def node_types():
    # V3 caches each concrete class's Schema.
    return tuple(definition.load() for definition in NODE_DEFINITIONS)
