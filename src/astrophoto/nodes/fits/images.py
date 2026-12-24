"""FITS selection and display-to-array coordinate conversion for node consumers."""

from collections.abc import Iterable
from typing import Any

from astropy.io import fits
from astropy.io.fits.header import Header

from ..declarations.parameters import Points, Rect


def first_image(hdus: Iterable[Any]) -> Any:
    """Select the first nonempty mono or RGB image HDU."""
    for hdu in hdus:
        if isinstance(hdu, (fits.PrimaryHDU, fits.ImageHDU, fits.CompImageHDU)):
            shape = hdu.shape
            if (len(shape) == 2 or len(shape) == 3 and shape[0] == 3) and min(shape) > 0:
                return hdu
    raise ValueError("Expected a mono or RGB FITS image HDU")


def matrix_rect(rect: Rect | None, height: int, header: Header) -> Rect | None:
    """Translate a displayed rectangle to storage rows using the FITS row order."""
    if rect is None or str(header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN":
        return rect
    x, y, w, h = rect
    return x, height - y - h, w, h


def matrix_points(points: Points | None, height: int, header: Header) -> Points | None:
    """Translate display points to zero-based storage coordinates."""
    if not points or str(header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN":
        return points
    return tuple((x, height - 1 - y) for x, y in points)
