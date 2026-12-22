"""Read managed FITS images and write generated float32 results."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io import fits  # type: ignore[import-untyped]
from astropy.io.fits.header import Header  # type: ignore[import-untyped]
from astropy.io.fits.hdu.hdulist import fitsopen  # type: ignore[import-untyped]
from numpy.typing import NDArray

from astrophoto.node_sdk.fits import first_image

Pixels = NDArray[np.float32]
open_fits: Callable[..., Any] = fitsopen
write: Callable[..., None] = fits.writeto


def require_finite(pixels: Pixels) -> None:
    if not np.isfinite(pixels).all():
        raise ValueError("This operation requires finite pixels. Crop invalid borders or correct the source first.")


def require_debayered(header: Header) -> None:
    if str(header.get("BAYERPAT", "")).strip():
        raise ValueError("Process the Bayer mosaic with Debayer first.")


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
