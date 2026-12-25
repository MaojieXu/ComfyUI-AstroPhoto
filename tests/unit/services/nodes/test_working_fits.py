"""Verify FITS working-file coordinate and sample conversion invariants."""

import numpy
from astropy.io import fits
from hypothesis import HealthCheck, assume, given, settings, strategies
from hypothesis.extra import numpy as hypothesis_extra_numpy

from astrophoto.services.nodes.working_fits import (
    FitsSampleScaleProcessor,
    build_fits_sample_scale,
    resolve_working_sample_scale,
    select_primary_image_hdu,
    translate_display_points,
    translate_display_rectangle,
)


@given(
    image_width_pixels=strategies.integers(min_value=1, max_value=2000),
    image_height_pixels=strategies.integers(min_value=1, max_value=2000),
    horizontal_start_pixels=strategies.integers(min_value=0, max_value=2000),
    vertical_start_pixels=strategies.integers(min_value=0, max_value=2000),
    rectangle_width_pixels=strategies.integers(min_value=1, max_value=2000),
    rectangle_height_pixels=strategies.integers(min_value=1, max_value=2000),
)
@settings(
    max_examples=40,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.filter_too_much],
)
def test_display_rectangle_round_trip_preserves_storage_bounds(
    image_width_pixels,
    image_height_pixels,
    horizontal_start_pixels,
    vertical_start_pixels,
    rectangle_width_pixels,
    rectangle_height_pixels,
):
    """Map display rectangles to bottom-up storage rows and back without drift."""
    assume(horizontal_start_pixels + rectangle_width_pixels <= image_width_pixels)
    assume(vertical_start_pixels + rectangle_height_pixels <= image_height_pixels)
    display_rectangle_bounds = (
        horizontal_start_pixels,
        vertical_start_pixels,
        rectangle_width_pixels,
        rectangle_height_pixels,
    )
    fits_header_values = fits.Header({"ROWORDER": "BOTTOM-UP"})

    storage_rectangle_bounds = translate_display_rectangle(
        display_rectangle_bounds,
        image_height_pixels,
        fits_header_values,
    )
    round_trip_rectangle_bounds = translate_display_rectangle(
        storage_rectangle_bounds,
        image_height_pixels,
        fits_header_values,
    )

    assert storage_rectangle_bounds is not None
    assert 0 <= storage_rectangle_bounds[1] <= image_height_pixels
    assert storage_rectangle_bounds[1] + rectangle_height_pixels <= image_height_pixels
    assert round_trip_rectangle_bounds == display_rectangle_bounds


@given(
    image_height_pixels=strategies.integers(min_value=1, max_value=2000),
    vertical_point_values=strategies.lists(
        strategies.integers(min_value=0, max_value=2000),
        min_size=1,
        max_size=8,
    ),
    horizontal_point_values=strategies.lists(
        strategies.integers(min_value=0, max_value=2000),
        min_size=1,
        max_size=8,
    ),
)
@settings(max_examples=30, deadline=None, derandomize=True)
def test_display_points_round_trip_preserves_coordinates(
    image_height_pixels,
    vertical_point_values,
    horizontal_point_values,
):
    """Map displayed sampling points to bottom-up rows and back exactly."""
    display_point_values = tuple(zip(horizontal_point_values, vertical_point_values, strict=False))
    assume(all(vertical_pixel_value < image_height_pixels for horizontal_pixel_value, vertical_pixel_value in display_point_values))
    fits_header_values = fits.Header({"ROWORDER": "BOTTOM-UP"})

    storage_point_values = translate_display_points(
        display_point_values,
        image_height_pixels,
        fits_header_values,
    )
    round_trip_point_values = translate_display_points(
        storage_point_values,
        image_height_pixels,
        fits_header_values,
    )

    assert round_trip_point_values == display_point_values


@given(stored_sample_codes=hypothesis_extra_numpy.arrays(dtype=numpy.int16, shape=(2, 5)))
@settings(max_examples=30, deadline=None, derandomize=True)
def test_working_sample_scaling_preserves_all_uint16_values(stored_sample_codes):
    """Normalize every signed FITS storage code to the Float32 working range."""
    fits_header_values = fits.Header({"BITPIX": 16, "BZERO": 32768})

    sample_scale_value = resolve_working_sample_scale(fits_header_values)
    converted_sample_pixels = sample_scale_value.convert_working_pixels(stored_sample_codes)
    expected_sample_pixels = ((stored_sample_codes.astype(numpy.float64) + 32768) / 65535).astype(numpy.float32)

    numpy.testing.assert_array_equal(converted_sample_pixels, expected_sample_pixels)


def test_fits_sample_scale_sets_blank_values_to_nan():
    """Convert invalid FITS blank markers to NaN while preserving finite samples."""
    fits_header_values = fits.Header({"BITPIX": 16, "BLANK": 7, "BSCALE": 2, "BZERO": 10})
    stored_sample_codes = numpy.asarray([[0, 7, 20]], dtype=numpy.uint16)

    sample_scale_value = build_fits_sample_scale(fits_header_values)
    converted_sample_pixels = sample_scale_value.apply_sample_scale(stored_sample_codes)

    assert converted_sample_pixels[0, 0] == 10.0
    assert numpy.isnan(converted_sample_pixels[0, 1])
    assert converted_sample_pixels[0, 2] == 50.0


def test_identity_sample_scale_preserves_negative_highlight_and_nan():
    """Retain out-of-unit values during the identity working conversion."""
    stored_sample_pixels = numpy.asarray([[[-1.5, 0.0, 0.5, 2.0, numpy.nan]]], dtype=numpy.float32)

    converted_sample_pixels = FitsSampleScaleProcessor(1, 0, None).convert_working_pixels(stored_sample_pixels)

    numpy.testing.assert_array_equal(converted_sample_pixels, stored_sample_pixels)


def test_primary_image_selection_skips_empty_primary_hdu():
    """Select the first non-empty supported image HDU in an opened FITS list."""
    empty_primary_image_hdu = fits.PrimaryHDU()
    supported_image_hdu = fits.ImageHDU(numpy.ones((3, 4), dtype=numpy.float32))

    selected_image_hdu = select_primary_image_hdu([empty_primary_image_hdu, supported_image_hdu])

    assert selected_image_hdu is supported_image_hdu
