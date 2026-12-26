"""Measure reference colors in working RGB images."""

import numpy
from numpy.typing import NDArray
from photutils.background import MedianBackground

from astrophoto.nodes import RectangleGeometryValue

from ...environment import Float32ImageArray


def measure_rgb_region_medians(
    source_image_pixels: Float32ImageArray,
    storage_region_rectangle: RectangleGeometryValue,
    *,
    region_error_label: str,
) -> NDArray[numpy.float64]:
    """Measure each channel independently, masking non-finite samples.

    Args:
        source_image_pixels: Channel-first RGB pixels checked by the calling node.
        storage_region_rectangle: Left, top, width and height in storage row order.
        region_error_label: Node and region name used for invalid bounds.
    """
    region_left_pixels, region_top_pixels, region_width_pixels, region_height_pixels = storage_region_rectangle
    image_height_pixels, image_width_pixels = source_image_pixels.shape[-2:]
    if (
        region_left_pixels < 0
        or region_top_pixels < 0
        or region_width_pixels <= 0
        or region_height_pixels <= 0
        or region_left_pixels + region_width_pixels > image_width_pixels
        or region_top_pixels + region_height_pixels > image_height_pixels
    ):
        raise ValueError(f"{region_error_label} {storage_region_rectangle} is outside the image")
    region_rgb_pixels = source_image_pixels[
        :,
        region_top_pixels : region_top_pixels + region_height_pixels,
        region_left_pixels : region_left_pixels + region_width_pixels,
    ]
    median_background_estimator = MedianBackground()
    return numpy.asarray(
        [median_background_estimator(numpy.ma.masked_invalid(region_channel_plane)) for region_channel_plane in region_rgb_pixels],
        dtype=numpy.float64,
    )
