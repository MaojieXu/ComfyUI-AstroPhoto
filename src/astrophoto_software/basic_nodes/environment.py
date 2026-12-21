"""Read managed FITS images and write generated float32 results."""

from collections.abc import Callable, Iterable
from math import isfinite
from pathlib import Path
from typing import Any, Literal

import numpy as np
from astropy.io import fits
from astropy.io.fits.header import Header
from astropy.io.fits.hdu.hdulist import fitsopen
from numpy.typing import NDArray

from astrophoto.node_sdk.fits import first_image

Pixels = NDArray[np.float32]
open_fits: Callable[..., Any] = fitsopen
write: Callable[..., None] = fits.writeto
Normalization = Literal["none", "additive", "multiplicative", "additive_scaling", "multiplicative_scaling"]
_NORMALIZATIONS = frozenset({"none", "additive", "multiplicative", "additive_scaling", "multiplicative_scaling"})
_SECTION_BYTES = 32 << 20
_NORMALIZATION_SAMPLE_LIMIT = 1_000_000


def _normalization_coefficients(
    frames: tuple[Path, ...],
    shape: tuple[int, ...],
    rows: int,
    checkpoint: Callable[[], None],
    normalization: str,
    reference_frame: int,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    if isinstance(reference_frame, bool) or not isinstance(reference_frame, int) or not 0 <= reference_frame < len(frames):
        raise ValueError(f"Normalization reference frame must be in [0, {len(frames) - 1}], got {reference_frame}")

    planes = shape[0] if len(shape) == 3 else 1
    scales = np.ones((len(frames), planes), dtype=np.float64)
    offsets = np.zeros((len(frames), planes), dtype=np.float64)

    height, width = shape[-2:]
    per_plane = max(1, _NORMALIZATION_SAMPLE_LIMIT // planes)
    stride = max(1, (height * width + per_plane - 1) // per_plane)
    positions = np.arange(0, height * width, stride, dtype=np.int64)
    centers = np.full((len(frames), planes), np.nan, dtype=np.float64)
    deviations = np.full_like(centers, np.nan)

    for index, frame in enumerate(frames):
        samples = np.empty((planes, len(positions)), dtype=np.float32)
        with open_fits(frame, memmap=False) as hdus:
            hdu = first_image(hdus)
            if hdu.shape != shape:
                raise ValueError(f"Stack expected {shape}, got {hdu.shape} in {frame.name}")
            for start in range(0, height, rows):
                checkpoint()
                stop = min(start + rows, height)
                lower = int(np.searchsorted(positions, start * width, side="left"))
                upper = int(np.searchsorted(positions, stop * width, side="left"))
                if lower == upper:
                    continue
                local = positions[lower:upper] - start * width
                section = np.asarray(hdu.section[..., start:stop, :], dtype=np.float32)
                samples[:, lower:upper] = section.reshape(planes, -1)[:, local]

        for plane in range(planes):
            finite = samples[plane][np.isfinite(samples[plane])].astype(np.float64)
            if not finite.size:
                continue
            center = float(np.median(finite))
            centers[index, plane] = center
            deviations[index, plane] = float(np.median(np.abs(finite - center)))

    reference_centers = centers[reference_frame]
    reference_deviations = deviations[reference_frame]
    if not np.isfinite(reference_centers).all():
        raise ValueError(f"Reference frame {reference_frame} has no finite pixels in every image plane")
    if normalization.startswith("multiplicative") and np.any(reference_centers == 0.0):
        raise ValueError("Multiplicative normalization requires a nonzero reference median")

    for index in range(len(frames)):
        if index == reference_frame:
            continue
        for plane in range(planes):
            center = centers[index, plane]
            deviation = deviations[index, plane]
            if not isfinite(center):
                continue
            reference_center = reference_centers[plane]
            reference_deviation = reference_deviations[plane]

            if normalization in ("additive", "additive_scaling"):
                scale = 1.0
                if normalization == "additive_scaling" and isfinite(deviation) and deviation != 0.0 and reference_deviation != 0.0:
                    scale = reference_deviation / deviation
                scales[index, plane] = scale
                offsets[index, plane] = reference_center - center * scale
            else:
                if center == 0.0:
                    raise ValueError(f"Multiplicative normalization cannot use frame {index} with a zero median")
                center_scale = reference_center / center
                residual_scale = 1.0
                adjusted_deviation = deviation * abs(center_scale) if isfinite(deviation) else np.nan
                if (
                    normalization == "multiplicative_scaling"
                    and isfinite(adjusted_deviation)
                    and adjusted_deviation != 0.0
                    and reference_deviation != 0.0
                ):
                    residual_scale = reference_deviation / adjusted_deviation
                scales[index, plane] = center_scale * residual_scale
                offsets[index, plane] = reference_center * (1.0 - residual_scale)
    return scales, offsets


class BasicNodesEnvironment:
    def load(self, source: Path) -> tuple[Pixels, Header]:
        with open_fits(source, memmap=False) as hdus:
            image = first_image(hdus)
            return np.asarray(image.data, dtype=np.float32), image.header.copy()

    def grid_header(self, source: Header, *, reference: Header | None = None) -> Header:
        """Keep acquisition facts on a new grid without claiming the original spatial calibration."""
        header = Header()
        for key in ("EXPTIME", "EXPOSURE", "DATE-OBS", "FILTER", "GAIN", "BUNIT", "INSTRUME", "OBJECT", "CTYPE3"):
            if key in source:
                header[key] = source[key]
        grid = reference if reference is not None else source
        if "ROWORDER" in grid:
            header["ROWORDER"] = grid["ROWORDER"]
        return header

    def save(self, pixels: Pixels, header: Header, destination: Path) -> None:
        remove: Callable[..., None] = header.remove
        for key in ("CHECKSUM", "DATASUM", "BSCALE", "BZERO", "BLANK"):
            remove(key, ignore_missing=True)
        write(destination, np.asarray(pixels, dtype=np.float32), header=header)

    def integrate(
        self,
        source: Path | Iterable[Path],
        checkpoint: Callable[[], None],
        combine: Callable[[Pixels], tuple[Pixels, Pixels | None]],
        *,
        rejection: bool = False,
        normalization: Normalization = "none",
        reference_frame: int = 0,
    ) -> tuple[Pixels | tuple[Pixels, Pixels], Header]:
        """Combine matching matrix rows in bounded FITS sections.

        Optional normalization matches each frame or RGB plane to a chosen reference
        frame before combining. Its robust center and MAD statistics are sampled
        independently of the row chunks so every chunk receives the same transform.
        """
        frames = (
            tuple(source)
            if not isinstance(source, Path)
            else tuple(sorted(p for p in source.iterdir() if p.suffix.lower() in {".fits", ".fit", ".fts"} and p.is_file()))
        )
        if not frames:
            raise ValueError("Stack found no FITS frames")
        if normalization not in _NORMALIZATIONS:
            raise ValueError(f"Unsupported normalization: {normalization}")
        with open_fits(frames[0], memmap=False) as hdus:
            first = first_image(hdus)
            shape = first.shape
            header = first.header.copy()
        for key in ("BSCALE", "BZERO", "BLANK"):
            header.pop(key, None)
        output = np.empty(shape, dtype=np.float32)
        rejected = np.empty_like(output) if rejection else None
        height, width = shape[-2:]
        rows = max(1, _SECTION_BYTES // (len(frames) * width * 4 * (3 if output.ndim == 3 else 1)))
        coefficients = (
            _normalization_coefficients(frames, shape, rows, checkpoint, normalization, reference_frame)
            if normalization != "none"
            else None
        )
        coefficient_shape = (len(frames), *shape[:-2], 1, 1)
        scales = coefficients[0].astype(np.float32).reshape(coefficient_shape) if coefficients is not None else None
        offsets = coefficients[1].astype(np.float32).reshape(coefficient_shape) if coefficients is not None else None
        for start in range(0, height, rows):
            stop = min(start + rows, height)
            block = np.empty((len(frames), *shape[:-2], stop - start, width), dtype=np.float32)
            for index, frame in enumerate(frames):
                checkpoint()
                with open_fits(frame, memmap=False) as hdus:
                    hdu = first_image(hdus)
                    if hdu.shape != shape:
                        raise ValueError(f"Stack expected {shape}, got {hdu.shape} in {frame.name}")
                    block[index] = hdu.section[..., start:stop, :]
            if scales is not None and offsets is not None:
                with np.errstate(invalid="ignore", over="ignore"):
                    block *= scales
                    block += offsets
            result, fraction = combine(block)
            output[..., start:stop, :] = result
            if rejected is not None:
                rejected[..., start:stop, :] = fraction
        return (output if rejected is None else (output, rejected)), header

    def fill_missing(self, pixels: Pixels) -> tuple[Pixels, NDArray[np.bool_]]:
        """Fill internal gaps for filtering and return the original invalid mask."""
        missing = ~np.isfinite(pixels)
        if not missing.any():
            return pixels, missing
        from scipy.ndimage import distance_transform_edt

        filled = pixels.copy()
        height, width = pixels.shape[-2:]
        for plane, gaps in zip(filled.reshape(-1, height, width), missing.reshape(-1, height, width), strict=True):
            if gaps.any() and not gaps.all():
                nearest = distance_transform_edt(gaps, return_distances=False, return_indices=True)
                plane[gaps] = plane[tuple(nearest[:, gaps])]
        return filled, missing
