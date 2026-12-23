"""Display-only 8-bit frames. Never use this lossy path for scientific pixels."""

from typing import BinaryIO

import numpy as np
from astropy.io import fits

from ...core.config.preview import PreviewSettings
from .pixels import PixelFrame


def _indices(length: int, target: int) -> np.ndarray:
    return ((np.arange(target) + 0.5) * (length / target)).astype(np.intp)


def _sample(pixels: np.ndarray, edge: int) -> np.ndarray:
    if pixels.ndim == 3:
        pixels = pixels[:3] if pixels.shape[0] >= 3 else pixels[0]
    if pixels.ndim not in (2, 3) or not pixels.size:
        raise ValueError("Unsupported primary image")
    height, width = pixels.shape[-2:]
    if edge == 0 or edge >= max(height, width):
        full = pixels.astype(np.float64)
        return np.moveaxis(full, 0, -1) if full.ndim == 3 else full
    factor = min(1.0, edge / max(height, width))
    h, w = max(1, round(height * factor)), max(1, round(width * factor))
    # Sample up to four locations per output pixel; never cast the entire sensor buffer.
    sy, sx = min(2, height // h), min(2, width // w)
    rows = _indices(height, h * sy)
    cols = _indices(width, w * sx)
    block = pixels[..., rows[:, None], cols].astype(np.float64)
    if sy * sx > 1:
        blocks = block.reshape(*block.shape[:-2], h, sy, w, sx)
        valid = np.isfinite(blocks)
        counts = valid.sum(axis=(-1, -3))
        summed = blocks.sum(axis=(-1, -3), where=valid)
        block = np.divide(summed, counts, out=np.full_like(summed, np.nan), where=counts > 0)
    return np.moveaxis(block, 0, -1) if block.ndim == 3 else block


def _stretch(image: np.ndarray, settings: PreviewSettings) -> np.ndarray:
    finite = np.isfinite(image)
    values = image[finite]
    if not values.size:
        raise ValueError("No finite pixels")
    low, high = np.percentile(values, settings.percentiles)
    if high <= low:
        low, high = values.min(), values.max()
    if high <= low:
        return np.zeros(image.shape, dtype=np.uint8)
    image[~finite] = low
    image -= low
    image /= high - low
    np.clip(image, 0, 1, out=image)
    image *= settings.stretch
    np.arcsinh(image, out=image)
    image *= 255 / np.arcsinh(settings.stretch)
    return np.rint(image).astype(np.uint8)


def render_matrix_preview(stream: BinaryIO, settings: PreviewSettings) -> PixelFrame:
    from .decoding.matrix import load_matrix

    image = _sample(load_matrix(stream)[0].transpose(2, 0, 1), settings.max_edge)
    stretched = _stretch(image, settings)
    height, width = stretched.shape[:2]
    return PixelFrame(width, height, 3 if stretched.ndim == 3 else 1, stretched.tobytes())


def render_preview(stream: BinaryIO, settings: PreviewSettings) -> PixelFrame:
    # A common positive linear scale and offset cancel in percentile normalization.
    # Read raw values to avoid materializing unsigned or scaled FITS arrays.
    with fits.open(stream, memmap=True, do_not_scale_image_data=True) as hdus:
        primary = hdus[0]
        image = _sample(primary.data, settings.max_edge)
        if primary.header.get("BSCALE", 1) < 0:
            image *= -1
        del primary.data
    stretched = _stretch(image, settings)
    height, width = stretched.shape[:2]
    return PixelFrame(width, height, 3 if stretched.ndim == 3 else 1, stretched.tobytes())
