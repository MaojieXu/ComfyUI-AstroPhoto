"""Node-only contribution for explicitly assembled hosts."""

from functools import cache

from astrophoto.workflow import SoftwareBundle

from .environment import TestEnvironment
from .nodes import merge_rgb, spatial, split_planes, threshold
from .registry import NODES
from .nodes import (
    star_alignment,
    median_stack,
    sigma_stack,
    background_extraction,
    linear_stretch,
    asinh_stretch,
    log_stretch,
    gamma_stretch,
    color_balance,
    saturation,
    contrast,
    gaussian_denoise,
    median_denoise,
    bilateral_denoise,
    unsharp_mask,
)

ASTRONOMY = (
    star_alignment.NODE,
    median_stack.NODE,
    sigma_stack.NODE,
    background_extraction.NODE,
    linear_stretch.NODE,
    asinh_stretch.NODE,
    log_stretch.NODE,
    gamma_stretch.NODE,
    color_balance.NODE,
    saturation.NODE,
    contrast.NODE,
    gaussian_denoise.NODE,
    median_denoise.NODE,
    bilateral_denoise.NODE,
    unsharp_mask.NODE,
)

TestBundle = SoftwareBundle(id="test", nodes=NODES, get_env=cache(TestEnvironment))
PreviewBundle = SoftwareBundle(
    id="test_preview",
    nodes=(split_planes.NODE, merge_rgb.NODE, threshold.NODE, *spatial.NODES, *ASTRONOMY),
    get_env=cache(TestEnvironment),
)
