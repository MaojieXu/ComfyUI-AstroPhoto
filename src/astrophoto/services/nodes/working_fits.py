"""Inspect and convert working FITS files for node execution and previews."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import isfinite
from typing import Any

import numpy
from astropy.io import fits
from astropy.io.fits.header import Header
from numpy.typing import NDArray

from ...nodes import RectangleGeometryValue

type FitsHeaderAlias = Header | Mapping[str, Any]
type FitsImageHduAlias = fits.PrimaryHDU | fits.ImageHDU | fits.CompImageHDU

_WORKING_SCRATCH_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class FitsSampleScaleProcessor:
    """Map stored FITS samples to working or display values."""

    sample_scale_factor: float
    sample_zero_offset: float
    sample_blank_value: int | None

    @property
    def is_identity_scale(self) -> bool:
        """Return whether every stored sample passes through without scaling or blank masking."""
        return self.sample_scale_factor == 1 and self.sample_zero_offset == 0 and self.sample_blank_value is None

    def apply_sample_scale(self, stored_sample_pixels: NDArray[numpy.generic]) -> NDArray[numpy.float64]:
        """Apply the sample transform using double precision.

        Args:
            stored_sample_pixels: Stored FITS sample values to convert.

        Returns:
            Double-precision samples with FITS invalid markers converted to NaN.
        """
        converted_sample_values = stored_sample_pixels.astype(numpy.float64)
        if self.sample_scale_factor != 1.0 or self.sample_zero_offset != 0.0:
            with numpy.errstate(invalid="ignore", over="ignore"):
                converted_sample_values *= self.sample_scale_factor
                converted_sample_values += self.sample_zero_offset
        if self.sample_blank_value is not None:
            converted_sample_values[stored_sample_pixels == self.sample_blank_value] = numpy.nan
        return converted_sample_values

    def convert_working_pixels(self, stored_sample_pixels: NDArray[numpy.generic]) -> NDArray[numpy.float32]:
        """Limit float64 scratch space while preparing full-resolution working pixels.

        Args:
            stored_sample_pixels: Stored FITS sample values to convert.

        Returns:
            Float32 pixels in the original shape, reusing unscaled Float32 input.
        """
        if self.is_identity_scale:
            return stored_sample_pixels.astype(numpy.float32, copy=False)
        converted_working_pixels = numpy.empty(stored_sample_pixels.shape, dtype=numpy.float32)
        image_channel_count = stored_sample_pixels.shape[0] if stored_sample_pixels.ndim == 3 else 1
        scratch_row_bytes = numpy.dtype(numpy.float64).itemsize * stored_sample_pixels.shape[-1] * image_channel_count
        block_row_count = max(1, _WORKING_SCRATCH_BYTES // scratch_row_bytes)
        for row_start_index in range(0, stored_sample_pixels.shape[-2], block_row_count):
            block_row_slice = slice(row_start_index, row_start_index + block_row_count)
            converted_working_pixels[..., block_row_slice, :] = self.apply_sample_scale(stored_sample_pixels[..., block_row_slice, :])
        return converted_working_pixels


def select_supported_image_hdu(opened_fits_hdus: Iterable[object]) -> FitsImageHduAlias:
    """Select the first non-empty mono or RGB image HDU.

    Args:
        opened_fits_hdus: Opened FITS HDU sequence.

    Returns:
        The first supported image HDU.

    Raises:
        ValueError: No non-empty mono or RGB image was found.
    """
    for opened_image_hdu in opened_fits_hdus:
        if isinstance(opened_image_hdu, (fits.PrimaryHDU, fits.ImageHDU, fits.CompImageHDU)):
            opened_image_shape = opened_image_hdu.shape
            if (len(opened_image_shape) == 2 or len(opened_image_shape) == 3 and opened_image_shape[0] == 3) and min(
                opened_image_shape
            ) > 0:
                return opened_image_hdu
    raise ValueError("Expected a mono or RGB FITS image HDU")


def has_top_down_rows(fits_header_values: FitsHeaderAlias) -> bool:
    """Return whether the FITS header explicitly declares display-oriented rows."""
    return str(fits_header_values.get("ROWORDER", "")).strip().upper() == "TOP-DOWN"


def translate_display_rectangle(
    display_rectangle_bounds: RectangleGeometryValue,
    image_height_pixels: int,
    *,
    is_top_down: bool,
) -> RectangleGeometryValue:
    """Translate a displayed crop to the row order of the source image.

    Args:
        display_rectangle_bounds: Left, top, width and height in displayed pixels.
        image_height_pixels: Image height in pixels.
        is_top_down: Whether storage starts with the top display row.

    Returns:
        Equivalent rectangle in storage row coordinates.
    """
    if is_top_down:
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


def build_fits_sample_scale(
    fits_header_values: FitsHeaderAlias,
    *,
    minimum_display_value: float = 0.0,
    sample_value_divisor: float = 1.0,
) -> FitsSampleScaleProcessor:
    """Build sample coefficients from FITS header scaling and display units.

    Args:
        fits_header_values: FITS header or equivalent mapping.
        minimum_display_value: Lower display value subtracted after scaling.
        sample_value_divisor: Divisor applied to normalized working samples.

    Returns:
        Explicit stored-sample to display-value conversion coefficients.
    """
    sample_scale_factor = float(fits_header_values.get("BSCALE", 1))
    sample_zero_offset = float(fits_header_values.get("BZERO", 0))
    sample_blank_value = fits_header_values.get("BLANK") if int(fits_header_values["BITPIX"]) > 0 else None
    return FitsSampleScaleProcessor(
        (sample_scale_factor if isfinite(sample_scale_factor) else 0.0) / sample_value_divisor,
        ((sample_zero_offset if isfinite(sample_zero_offset) else 0.0) - minimum_display_value) / sample_value_divisor,
        int(sample_blank_value) if sample_blank_value is not None else None,
    )


def resolve_working_sample_divisor(fits_header_values: FitsHeaderAlias) -> float:
    """Normalize ordinary unsigned camera codes while preserving calibrated samples.

    Args:
        fits_header_values: FITS header or equivalent mapping.

    Returns:
        Divisor converting ordinary integer camera samples to the working range.
    """
    if str(fits_header_values.get("BUNIT", "")).strip().lower() not in ("", "adu", "count", "counts"):
        return 1.0
    if fits_header_values.get("BSCALE", 1) != 1:
        return 1.0
    sample_zero_offset = fits_header_values.get("BZERO", 0)
    if fits_header_values["BITPIX"] == 8 and sample_zero_offset == 0:
        return 255.0
    if fits_header_values["BITPIX"] == 16 and sample_zero_offset == 32768:
        return 65535.0
    return 1.0
