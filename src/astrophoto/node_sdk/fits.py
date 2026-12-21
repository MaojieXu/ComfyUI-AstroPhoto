"""FITS selection and display-to-array coordinate conversion for node consumers."""

from collections.abc import Iterable
from typing import Any

from astropy.io import fits
from astropy.io.fits.header import Header

from .parameters import Points, Rect


def first_image(hdus: Iterable[Any]) -> Any:
    for hdu in hdus:
        if isinstance(hdu, (fits.PrimaryHDU, fits.ImageHDU, fits.CompImageHDU)):
            shape = hdu.shape
            if (len(shape) == 2 or len(shape) == 3 and shape[0] == 3) and min(shape) > 0:
                return hdu
    raise ValueError("Expected a mono or RGB FITS image HDU")


def matrix_rect(rect: Rect | None, height: int, header: Header) -> Rect | None:
    if rect is None or str(header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN":
        return rect
    x, y, w, h = rect
    return x, height - y - h, w, h


def matrix_points(points: Points | None, height: int, header: Header) -> Points | None:
    if not points or str(header.get("ROWORDER", "")).strip().upper() == "TOP-DOWN":
        return points
    return tuple((x, height - 1 - y) for x, y in points)
