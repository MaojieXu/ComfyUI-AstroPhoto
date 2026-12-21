"""Read managed FITS images and write generated float32 results."""

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io import fits
from astropy.io.fits.header import Header
from astropy.io.fits.hdu.hdulist import fitsopen
from numpy.typing import NDArray

from astrophoto.node_sdk.fits import first_image

Pixels = NDArray[np.float32]
open_fits: Callable[..., Any] = fitsopen
write: Callable[..., None] = fits.writeto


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
    ) -> tuple[Pixels | tuple[Pixels, Pixels], Header]:
        """Combine matching matrix rows in bounded FITS sections."""
        frames = (
            tuple(source)
            if not isinstance(source, Path)
            else tuple(sorted(p for p in source.iterdir() if p.suffix.lower() in {".fits", ".fit", ".fts"} and p.is_file()))
        )
        if not frames:
            raise ValueError("Stack found no FITS frames")
        with open_fits(frames[0], memmap=False) as hdus:
            first = first_image(hdus)
            shape = first.shape
            header = first.header.copy()
        for key in ("BSCALE", "BZERO", "BLANK"):
            header.pop(key, None)
        output = np.empty(shape, dtype=np.float32)
        rejected = np.empty_like(output) if rejection else None
        height, width = shape[-2:]
        rows = max(1, (32 << 20) // (len(frames) * width * 4 * (3 if output.ndim == 3 else 1)))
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
