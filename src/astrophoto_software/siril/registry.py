"""Explicit Siril node registry."""

from astrophoto.node_sdk import NodeDefinition

from .nodes.color import negative, remove_green_noise
from .nodes.detail import gaussian_blur, unsharp_mask
from .nodes.geometry import mirror_x, mirror_y, pixel_binning, rotate_180
from .nodes.stretch import asinh_stretch, auto_stretch, linear_stretch, midtone_transfer

NODES: tuple[NodeDefinition, ...] = (
    auto_stretch.NODE,
    asinh_stretch.NODE,
    linear_stretch.NODE,
    midtone_transfer.NODE,
    negative.NODE,
    remove_green_noise.NODE,
    pixel_binning.NODE,
    mirror_x.NODE,
    mirror_y.NODE,
    rotate_180.NODE,
    gaussian_blur.NODE,
    unsharp_mask.NODE,
)
