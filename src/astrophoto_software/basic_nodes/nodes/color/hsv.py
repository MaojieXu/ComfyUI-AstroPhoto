"""Adjust display RGB in bounded strips, preserving missing color samples."""

import numpy as np
from skimage.color import hsv2rgb, rgb2hsv

from ...environment import Pixels


def adjust_hsv(pixels: Pixels, *, hue: float = 0.0, saturation: float = 1.0) -> Pixels:
    if pixels.ndim != 3 or pixels.shape[0] != 3:
        raise ValueError(f"Expected an RGB image, received {pixels.shape}")
    result = np.empty_like(pixels, dtype=np.float32)
    # hsv2rgb builds several temporary channel arrays. Each pixel is independent.
    for start in range(0, pixels.shape[1], 256):
        rows = slice(start, start + 256)
        rgb = pixels[:, rows]
        if np.any(rgb < 0) or np.any(rgb > 1):
            raise ValueError("HSV adjustment requires finite RGB colors in [0, 1]")
        missing = np.isnan(rgb).any(axis=0)
        hsv = rgb2hsv(np.where(missing, 0.0, rgb), channel_axis=0)
        if hue:
            hsv[0] = (hsv[0] + hue / 360.0) % 1.0
        if saturation != 1.0:
            np.clip(hsv[1] * saturation, 0.0, 1.0, out=hsv[1])
        output = result[:, rows]
        output[...] = hsv2rgb(hsv, channel_axis=0)
        output[:, missing] = np.nan
    return result
