"""Explicit Siril node registry."""

from astrophoto.nodes import HostNodeDefinition

from .nodes.color import negative, remove_green_noise
from .nodes.detail import gaussian_blur, unsharp_mask
from .nodes.geometry import mirror_x, mirror_y, pixel_binning, rotate_180
from .nodes.stretch import asinh_stretch, linear_stretch, midtone_transfer

SIRIL_NODE_DEFINITIONS: tuple[HostNodeDefinition, ...] = (
    asinh_stretch.ASINH_STRETCH_NODE_DEFINITION,
    linear_stretch.LINEAR_STRETCH_NODE_DEFINITION,
    midtone_transfer.MIDTONE_TRANSFER_NODE_DEFINITION,
    negative.NEGATIVE_NODE_DEFINITION,
    remove_green_noise.REMOVE_GREEN_NOISE_NODE_DEFINITION,
    pixel_binning.PIXEL_BINNING_NODE_DEFINITION,
    mirror_x.MIRROR_X_NODE_DEFINITION,
    mirror_y.MIRROR_Y_NODE_DEFINITION,
    rotate_180.ROTATE_180_NODE_DEFINITION,
    gaussian_blur.GAUSSIAN_BLUR_NODE_DEFINITION,
    unsharp_mask.UNSHARP_MASK_NODE_DEFINITION,
)
