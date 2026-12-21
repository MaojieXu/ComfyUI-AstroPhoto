"""Read and reduce linear FITS frames for preview computation."""

from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager, contextmanager
from importlib import import_module
from pathlib import Path
from typing import Any, Protocol, cast

import numpy as np
from numpy.typing import NDArray

from ....node_sdk.fits import first_image
from ....node_sdk.samples import SampleScale, sample_scale, working_divisor, working_scale
from .stretch import Pixels, resize_linear_plane


class Header(Protocol):
    """Subset of the untyped Astropy Header API used in preview processing."""

    def __iter__(self) -> Iterator[str]: ...
    def __contains__(self, key: object) -> bool: ...
    def __getitem__(self, key: str) -> Any: ...
    def get(self, key: str, default: object = None) -> Any: ...
    def copy(self) -> "Header": ...
    def pop(self, key: str, default: object) -> object: ...
    def update(self, other: "Header") -> None: ...


class ImageHDU(Protocol):
    shape: tuple[int, ...]
    header: Header
    data: Pixels


class _WCS(Protocol):
    def slice(self, view: tuple[slice, slice]) -> "_WCS": ...
    def to_header(self, *, relax: bool) -> Header: ...


fits = import_module("astropy.io.fits")
_open_fits: Callable[..., AbstractContextManager[Iterable[object]]] = fits.open
_write_fits: Callable[..., None] = fits.writeto
_read_wcs: Callable[..., _WCS] = import_module("astropy.wcs").WCS


@contextmanager
def open_image(path: Path) -> Iterator[ImageHDU]:
    """Read only paths already resolved by the asset service or held under a publication lease."""
    with _open_fits(path, mode="readonly", memmap=True, do_not_scale_image_data=True) as hdus:
        yield cast(ImageHDU, first_image(hdus))


def image_size(path: Path) -> tuple[int, int]:
    """Return width and height of the first supported image HDU without decoding its pixels."""
    with open_image(path) as hdu:
        height, width = hdu.shape[-2:]
    return width, height


def integer_range(header: Header) -> tuple[float, float] | None:
    """Map the stored FITS integer domain to physical samples. Floats have no implied limits."""
    bits = int(header["BITPIX"])
    if bits <= 0:
        return None
    samples = sample_scale(header)
    start = 0 if bits == 8 else -(1 << (bits - 1))
    a = start * samples.scale + samples.zero
    b = (start + (1 << bits) - 1) * samples.scale + samples.zero
    return (min(a, b), max(a, b)) if a != b else None


def default_display_range(header: Header) -> tuple[float, float]:
    return integer_range(header) or (0.0, 1.0)


def working_range(header: Header) -> tuple[float, float] | None:
    return (0.0, 1.0) if working_divisor(header) != 1 else integer_range(header)


def needs_conversion(header: Header) -> bool:
    return bool(header["BITPIX"] != -32 or header.get("BSCALE", 1) != 1 or header.get("BZERO", 0) != 0)


def _resize_mosaic(plane: NDArray[np.generic], size: tuple[int, int], period: int, samples: SampleScale) -> NDArray[np.float32]:
    width, height = size
    resized = np.empty((height, width), dtype=np.float32)
    for row in range(min(height, period)):
        for column in range(min(width, period)):
            target = resized[row::period, column::period]
            target[:] = resize_linear_plane(plane[row::period, column::period], target.shape[::-1], samples)
    return resized


def _resize_wcs(header: Header, scale_y: float, scale_x: float) -> None:
    if "CTYPE1" not in header and "CTYPE2" not in header:
        return
    wcs = _read_wcs(header, naxis=2)
    step_y = int(scale_y) if scale_y.is_integer() else scale_y
    step_x = int(scale_x) if scale_x.is_integer() else scale_x
    # Astropy can leave axis lengths unchanged for fractional strides. FITS
    # writing sets them from the resampled array.
    sliced = wcs.slice((slice(None, None, step_y), slice(None, None, step_x)))
    original: Header = wcs.to_header(relax=True)
    updated: Header = sliced.to_header(relax=True)
    for key in original:
        header.pop(key, None)
    for key in ("CD1_1", "CD1_2", "CD2_1", "CD2_2"):
        header.pop(key, None)
    header.update(updated)


def _reduced_dimensions(width: int, height: int, factor: int) -> tuple[int, int]:
    return max(1, round(width / factor)), max(1, round(height / factor))


def reduced_fits_bytes(source: Path, factor: int) -> int:
    """Estimate the staged float32 FITS size using its dimensions and one header block."""
    with open_image(source) as hdu:
        height, width = hdu.shape[-2:]
        channels = hdu.shape[0] if len(hdu.shape) == 3 else 1
    width, height = _reduced_dimensions(width, height, factor)
    payload = width * height * channels * 4
    block = 2880
    return block + (payload + block - 1) // block * block


def reduce_fits(source: Path, destination: Path, factor: int) -> None:
    """Prepare a working FITS directly at the requested resolution."""
    if factor < 1:
        raise ValueError("Preview reduction factor must be positive")
    with open_image(source) as hdu:
        header: Header = hdu.header.copy()
        height, width = hdu.shape[-2:]
        size = _reduced_dimensions(width, height, factor)
        samples = working_scale(header)
        if working_divisor(header) != 1:
            header.pop("BUNIT", None)
        pattern = str(header.get("BAYERPAT", "")).strip().upper()
        data: NDArray[np.generic] = hdu.data
        try:
            if factor == 1:
                pixels = samples.working_pixels(data)
            elif data.ndim == 3:
                pixels = np.stack([resize_linear_plane(plane, size, samples) for plane in data])
            elif pattern in {"RGGB", "BGGR", "GBRG", "GRBG"} or len(pattern) == 36:
                pixels = _resize_mosaic(data, size, 2 if len(pattern) == 4 else 6, samples)
            else:
                pixels = resize_linear_plane(data, size, samples)
        finally:
            del data, hdu.data
    if size != (width, height):
        _resize_wcs(header, height / size[1], width / size[0])
    for key in ("BSCALE", "BZERO", "BLANK", "CHECKSUM", "DATASUM"):
        header.pop(key, None)
    _write_fits(destination, pixels, header=header)
