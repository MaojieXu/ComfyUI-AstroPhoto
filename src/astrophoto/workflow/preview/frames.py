"""Prepare reduced linear FITS files without calling an external processor."""

from pathlib import Path

from ...assets import fits as frame_io
from ...core.errors import FailureEvidence, StorageError
from ...storage.manager import fingerprint, source_stat
from .stretch import resize_linear_plane


def write_linear_fits(source: Path, destination: Path, size: tuple[int, int], info, checkpoint) -> None:
    """Resize the selected image HDU before byte conversion or display stretch."""
    from astropy.io import fits

    pixels, header = linear_pixels(source, size, info, checkpoint, divisor=display_divisor(info))
    fits.writeto(destination, pixels, header)


def display_divisor(info) -> int:
    """Apply integer full-scale normalization only at the legacy display boundary."""
    return (1 << info.bitpix) - 1 if info.bitpix > 0 else 1


def linear_pixels(source: Path, size: tuple[int, int], info, checkpoint, *, divisor=1):
    """Reduce physical samples once, retaining CFA phases and the adjusted WCS."""
    import numpy as np
    from astropy.io import fits
    from astropy.wcs import WCS

    with fits.open(source, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
        _, hdu = frame_io.image_hdu(hdus)
        header = hdu.header.copy()
        scale = frame_io.scaling_value(header, "BSCALE", 1) / divisor
        zero = frame_io.scaling_value(header, "BZERO", 0) / divisor
        blank = header.get("BLANK") if info.bitpix > 0 else None
        width, height = size
        planes = []
        for index in range(info.channels):
            checkpoint()
            plane = hdu.data if info.channels == 1 else hdu.data[index]
            try:
                if info.cfa_period > 1 and info.channels == 1:
                    planes.append(_resize_mosaic(plane, size, info.cfa_period, scale, zero, blank, checkpoint))
                else:
                    planes.append(resize_linear_plane(plane, size, scale, zero, blank))
            finally:
                del plane
        if "CTYPE1" in header or "CTYPE2" in header:
            wcs = WCS(header, naxis=2)
            sliced = wcs.slice((slice(None, None, info.height / height), slice(None, None, info.width / width)))
            for key in wcs.to_header(relax=True):
                header.pop(key, None)
            for key in ("CD1_1", "CD1_2", "CD2_1", "CD2_2"):
                header.pop(key, None)
            header.update(sliced.to_header(relax=True))
        for key in ("BSCALE", "BZERO", "BLANK", "CHECKSUM", "DATASUM"):
            header.pop(key, None)
        checkpoint()
        pixels = planes[0] if len(planes) == 1 else np.stack(planes)
    if tuple(fingerprint(source_stat(source))) != info.revision:
        raise StorageError("SOURCE_CHANGED",
                           diagnostic=FailureEvidence("prepare_preview_cache", "source_changed"))
    pixels.setflags(write=False)
    return pixels, header


def _resize_mosaic(plane, size, period, scale, zero, blank, checkpoint):
    import numpy as np

    width, height = size
    resized = np.full((height, width), np.nan, dtype=np.float32)
    for row in range(min(height, period)):
        for column in range(min(width, period)):
            checkpoint()
            target = resized[row::period, column::period]
            source = plane[row::period, column::period]
            try:
                if source.size:
                    target[:] = resize_linear_plane(source, target.shape[::-1], scale, zero, blank)
            finally:
                del source
    return resized
