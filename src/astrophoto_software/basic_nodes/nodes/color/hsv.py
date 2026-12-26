"""Adjust display RGB in bounded strips, preserving missing color samples."""

import numpy
from skimage.color import hsv2rgb, rgb2hsv

from ...environment import Float32ImageArray, has_rgb_planes

_HSV_STRIP_HEIGHT_PIXELS = 256
_DEGREES_PER_TURN = 360.0


def change_hsv_color_samples(
    source_image_pixels: Float32ImageArray,
    *,
    hue_rotation_degrees: float = 0.0,
    saturation_scale_factor: float = 1.0,
) -> Float32ImageArray:
    """Adjust hue and saturation in bounded strips while preserving missing samples.

    Args:
        source_image_pixels: Float32 RGB image samples with normalized channels.
        hue_rotation_degrees: Hue rotation in degrees applied to every valid pixel.
        saturation_scale_factor: Multiplier applied to normalized HSV saturation.

    Returns:
        Float32 RGB image samples with adjusted hue and saturation.

    Raises:
        ValueError: The image is not RGB or a non-NaN sample is outside [0, 1].
    """
    if not has_rgb_planes(source_image_pixels):
        raise ValueError(f"Expected an RGB image, received {source_image_pixels.shape}")
    adjusted_rgb_pixels = numpy.empty_like(source_image_pixels, dtype=numpy.float32)
    # hsv2rgb builds several temporary channel arrays. Each pixel is independent.
    for strip_start_row in range(0, source_image_pixels.shape[1], _HSV_STRIP_HEIGHT_PIXELS):
        strip_row_slice = slice(strip_start_row, strip_start_row + _HSV_STRIP_HEIGHT_PIXELS)
        strip_rgb_pixels = source_image_pixels[:, strip_row_slice]
        if numpy.any(strip_rgb_pixels < 0) or numpy.any(strip_rgb_pixels > 1):
            raise ValueError("HSV adjustment requires finite RGB colors in [0, 1]")
        missing_pixel_mask = numpy.isnan(strip_rgb_pixels).any(axis=0)
        strip_hsv_samples = rgb2hsv(numpy.where(missing_pixel_mask, 0.0, strip_rgb_pixels), channel_axis=0)
        if hue_rotation_degrees:
            strip_hsv_samples[0] = (strip_hsv_samples[0] + hue_rotation_degrees / _DEGREES_PER_TURN) % 1.0
        if saturation_scale_factor != 1.0:
            numpy.clip(
                strip_hsv_samples[1] * saturation_scale_factor,
                0.0,
                1.0,
                out=strip_hsv_samples[1],
            )
        output_strip_pixels = adjusted_rgb_pixels[:, strip_row_slice]
        output_strip_pixels[...] = hsv2rgb(strip_hsv_samples, channel_axis=0)
        output_strip_pixels[:, missing_pixel_mask] = numpy.nan
    return adjusted_rgb_pixels
