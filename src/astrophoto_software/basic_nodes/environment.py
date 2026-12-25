"""Read managed FITS images and write generated float32 results."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io import fits
from astropy.io.fits.hdu.hdulist import fitsopen
from astropy.io.fits.header import Header
from numpy.typing import NDArray

from astrophoto.nodes import Rect

type Pixels = NDArray[np.float32]
open_fits: Callable[..., Any] = fitsopen
write: Callable[..., None] = fits.writeto


def select_primary_image_hdu(fits_hdu_sequence: Any) -> Any:
    """Select the first supported non-empty FITS image HDU.

    Args:
        fits_hdu_sequence: Opened FITS HDU sequence to inspect.

    Returns:
        First mono or RGB image HDU.
    """
    for opened_image_hdu in fits_hdu_sequence:
        if isinstance(opened_image_hdu, (fits.PrimaryHDU, fits.ImageHDU, fits.CompImageHDU)):
            opened_image_shape = opened_image_hdu.shape
            if (len(opened_image_shape) == 2 or len(opened_image_shape) == 3 and opened_image_shape[0] == 3) and min(
                opened_image_shape
            ) > 0:
                return opened_image_hdu
    raise ValueError("Expected a mono or RGB FITS image HDU")


def translate_display_rectangle(
    display_rectangle_bounds: Rect | None,
    image_height_pixels: int,
    fits_header_values: Header,
) -> Rect | None:
    """Translate a displayed selection into FITS storage row coordinates.

    Args:
        display_rectangle_bounds: Displayed rectangle or None.
        image_height_pixels: Image height in pixels.
        fits_header_values: FITS header carrying the optional ROWORDER card.

    Returns:
        Rectangle in storage row coordinates.
    """
    if display_rectangle_bounds is None or str(fits_header_values.get("ROWORDER", "")).strip().upper() == "TOP-DOWN":
        return display_rectangle_bounds
    (
        horizontal_start_pixels,
        vertical_start_pixels,
        rectangle_width_pixels,
        rectangle_height_pixels,
    ) = display_rectangle_bounds
    return (
        horizontal_start_pixels,
        image_height_pixels - vertical_start_pixels - rectangle_height_pixels,
        rectangle_width_pixels,
        rectangle_height_pixels,
    )


def require_finite(pixels: Pixels) -> None:
    if not np.isfinite(pixels).all():
        raise ValueError("This operation requires finite pixels. Crop invalid borders or correct the source first.")


def require_debayered(header: Header) -> None:
    if str(header.get("BAYERPAT", "")).strip():
        raise ValueError("Process the Bayer mosaic with Debayer first.")


class BasicNodesEnvironment:
    def load(self, source: Path) -> tuple[Pixels, Header]:
        with open_fits(source, memmap=False) as hdus:
            image = select_primary_image_hdu(hdus)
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
