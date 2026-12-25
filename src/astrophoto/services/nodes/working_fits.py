"""Inspect and convert working FITS files for node execution and previews."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import isfinite
from typing import Any

import numpy
from astropy.io import fits
from astropy.io.fits.header import Header
from numpy.typing import NDArray

from ...nodes import RectangleGeometryValue, SamplingPointValues


@dataclass(frozen=True, slots=True)
class FitsSampleScaleProcessor:
    """Hold the coefficients that convert stored FITS samples to display values."""

    sample_scale_factor: float
    sample_zero_offset: float
    sample_blank_value: int | None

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
            Float32 working pixels in the original array shape.
        """
        if self.sample_scale_factor == 1 and self.sample_zero_offset == 0 and self.sample_blank_value is None:
            return stored_sample_pixels.astype(numpy.float32, copy=False)
        converted_float_pixels = numpy.empty(stored_sample_pixels.shape, dtype=numpy.float32)
        working_row_count = max(
            1,
            (16 << 20) // (8 * stored_sample_pixels.shape[-1] * (stored_sample_pixels.shape[0] if stored_sample_pixels.ndim == 3 else 1)),
        )
        for row_start_index in range(0, stored_sample_pixels.shape[-2], working_row_count):
            converted_float_pixels[..., row_start_index : row_start_index + working_row_count, :] = self.apply_sample_scale(
                stored_sample_pixels[
                    ...,
                    row_start_index : row_start_index + working_row_count,
                    :,
                ]
            )
        return converted_float_pixels


def select_primary_image_hdu(opened_fits_hdus: Iterable[Any]) -> Any:
    """Select the first non-empty mono or RGB image HDU.

    Args:
        opened_fits_hdus: Opened FITS HDU sequence.

    Returns:
        The first supported image HDU.
    """
    for opened_image_hdu in opened_fits_hdus:
        if isinstance(opened_image_hdu, (fits.PrimaryHDU, fits.ImageHDU, fits.CompImageHDU)):
            opened_image_shape = opened_image_hdu.shape
            if (len(opened_image_shape) == 2 or len(opened_image_shape) == 3 and opened_image_shape[0] == 3) and min(
                opened_image_shape
            ) > 0:
                return opened_image_hdu
    raise ValueError("Expected a mono or RGB FITS image HDU")


def translate_display_rectangle(
    display_rectangle_bounds: RectangleGeometryValue | None,
    image_height_pixels: int,
    fits_header_values: Header,
) -> RectangleGeometryValue | None:
    """Translate a displayed rectangle to storage rows using FITS row order.

    Args:
        display_rectangle_bounds: Rectangle in displayed pixel coordinates, or None.
        image_height_pixels: Image height in pixels.
        fits_header_values: FITS header carrying the optional ROWORDER card.

    Returns:
        Equivalent rectangle in storage row coordinates.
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


def translate_display_points(
    display_point_values: SamplingPointValues | None,
    image_height_pixels: int,
    fits_header_values: Header,
) -> SamplingPointValues | None:
    """Translate displayed points to storage rows using FITS row order.

    Args:
        display_point_values: Points in displayed pixel coordinates, or None.
        image_height_pixels: Image height in pixels.
        fits_header_values: FITS header carrying the optional ROWORDER card.

    Returns:
        Equivalent points in storage row coordinates.
    """
    if not display_point_values or str(fits_header_values.get("ROWORDER", "")).strip().upper() == "TOP-DOWN":
        return display_point_values
    return tuple(
        (
            horizontal_pixel_value,
            image_height_pixels - 1 - vertical_pixel_value,
        )
        for horizontal_pixel_value, vertical_pixel_value in display_point_values
    )


def build_fits_sample_scale(
    fits_header_values: Any,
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


def resolve_working_sample_divisor(fits_header_values: Any) -> float:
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


def resolve_working_sample_scale(fits_header_values: Any) -> FitsSampleScaleProcessor:
    """Select the working pixel transform for one FITS source encoding.

    Args:
        fits_header_values: FITS header or equivalent mapping.

    Returns:
        Working sample conversion coefficients.
    """
    return build_fits_sample_scale(
        fits_header_values,
        sample_value_divisor=resolve_working_sample_divisor(fits_header_values),
    )
