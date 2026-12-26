"""Verify FITS working-file coordinate and sample conversion invariants."""

from unittest.mock import patch

import numpy
import pytest
from astropy.io import fits
from hypothesis import HealthCheck, assume, given, settings, strategies

from astrophoto.services.nodes import working_fits
from astrophoto.services.nodes.working_fits import (
    FitsSampleScaleProcessor,
    build_fits_sample_scale,
    resolve_working_sample_divisor,
    select_supported_image_hdu,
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
    storage_rectangle_bounds = translate_display_rectangle(display_rectangle_bounds, image_height_pixels, is_top_down=False)
    round_trip_rectangle_bounds = translate_display_rectangle(storage_rectangle_bounds, image_height_pixels, is_top_down=False)

    assert translate_display_rectangle(display_rectangle_bounds, image_height_pixels, is_top_down=True) == display_rectangle_bounds
    assert storage_rectangle_bounds[1] == image_height_pixels - (vertical_start_pixels + rectangle_height_pixels)
    assert 0 <= storage_rectangle_bounds[1] <= image_height_pixels
    assert storage_rectangle_bounds[1] + rectangle_height_pixels <= image_height_pixels
    assert round_trip_rectangle_bounds == display_rectangle_bounds


@given(
    image_height_pixels=strategies.integers(min_value=1, max_value=2000),
    display_row_indices=strategies.lists(
        strategies.integers(min_value=0, max_value=2000),
        min_size=1,
        max_size=8,
    ),
    display_column_indices=strategies.lists(
        strategies.integers(min_value=0, max_value=2000),
        min_size=1,
        max_size=8,
    ),
)
@settings(max_examples=30, deadline=None, derandomize=True)
def test_single_pixel_crops_round_trip_preserves_coordinates(
    image_height_pixels,
    display_row_indices,
    display_column_indices,
):
    """Map one-pixel crops to bottom-up storage and back to their display locations."""
    display_pixel_coordinates = tuple(zip(display_column_indices, display_row_indices, strict=False))
    assume(all(display_row_index < image_height_pixels for display_column_index, display_row_index in display_pixel_coordinates))
    for display_column_index, display_row_index in display_pixel_coordinates:
        displayed_pixel_bounds = (display_column_index, display_row_index, 1, 1)
        stored_pixel_bounds = translate_display_rectangle(displayed_pixel_bounds, image_height_pixels, is_top_down=False)
        assert stored_pixel_bounds == (display_column_index, image_height_pixels - 1 - display_row_index, 1, 1)
        assert translate_display_rectangle(stored_pixel_bounds, image_height_pixels, is_top_down=False) == displayed_pixel_bounds


def test_working_sample_scaling_preserves_all_uint16_values():
    """Normalize every signed FITS storage code to the Float32 working range."""
    stored_sample_codes = numpy.arange(-32768, 32768, dtype=numpy.int16).reshape(256, 256)
    fits_header_values = fits.Header({"BITPIX": 16, "BZERO": 32768})

    working_sample_divisor = resolve_working_sample_divisor(fits_header_values)
    assert working_sample_divisor == 65535
    working_sample_scale = build_fits_sample_scale(fits_header_values, sample_value_divisor=working_sample_divisor)
    converted_sample_pixels = working_sample_scale.convert_working_pixels(stored_sample_codes)
    expected_sample_pixels = ((stored_sample_codes.astype(numpy.float64) + 32768) / 65535).astype(numpy.float32)

    numpy.testing.assert_array_equal(converted_sample_pixels, expected_sample_pixels, strict=True)


def test_fits_sample_scale_sets_blank_values_to_nan():
    """Convert invalid FITS blank markers to NaN while preserving finite samples."""
    fits_header_values = fits.Header({"BITPIX": 16, "BLANK": 7, "BSCALE": 2, "BZERO": 10})
    stored_sample_codes = numpy.asarray([[0, 7, 20]], dtype=numpy.uint16)

    working_sample_scale = build_fits_sample_scale(fits_header_values)
    converted_sample_pixels = working_sample_scale.apply_sample_scale(stored_sample_codes)

    assert converted_sample_pixels[0, 0] == 10.0
    assert numpy.isnan(converted_sample_pixels[0, 1])
    assert converted_sample_pixels[0, 2] == 50.0


@pytest.mark.parametrize("stored_image_shape", [(5, 4), (3, 5, 4)])
def test_working_scale_limits_float64_rows_and_keeps_source_codes(stored_image_shape):
    """Fit two complete rows per block, then convert the last row and its blank marker."""
    stored_sample_codes = numpy.arange(numpy.prod(stored_image_shape), dtype=numpy.int16).reshape(stored_image_shape)
    stored_sample_codes[..., -1, -1] = -1
    original_sample_codes = stored_sample_codes.copy()
    expected_working_pixels = original_sample_codes.astype(numpy.float32)
    expected_working_pixels[original_sample_codes == -1] = numpy.nan
    working_sample_scale = FitsSampleScaleProcessor(1, 0, -1)
    scratch_row_bytes = stored_sample_codes[..., 0, :].size * numpy.dtype(numpy.float64).itemsize

    with (
        patch.object(working_fits, "_WORKING_SCRATCH_BYTES", scratch_row_bytes * 5 // 2),
        patch.object(
            FitsSampleScaleProcessor,
            "apply_sample_scale",
            autospec=True,
            side_effect=FitsSampleScaleProcessor.apply_sample_scale,
        ) as scale_block_mock,
    ):
        converted_working_pixels = working_sample_scale.convert_working_pixels(stored_sample_codes)

    assert [scale_block_call.args[1].shape[-2] for scale_block_call in scale_block_mock.call_args_list] == [2, 2, 1]
    numpy.testing.assert_array_equal(converted_working_pixels, expected_working_pixels, strict=True)
    numpy.testing.assert_array_equal(stored_sample_codes, original_sample_codes, strict=True)


def test_identity_sample_scale_preserves_negative_highlight_and_nan():
    """Retain out-of-unit values during the identity working conversion."""
    stored_sample_pixels = numpy.asarray([[[-1.5, 0.0, 0.5, 2.0, numpy.nan]]], dtype=numpy.float32)

    converted_sample_pixels = FitsSampleScaleProcessor(1, 0, None).convert_working_pixels(stored_sample_pixels)

    assert converted_sample_pixels is stored_sample_pixels
    numpy.testing.assert_array_equal(converted_sample_pixels, stored_sample_pixels)


def test_image_selection_skips_empty_primary_and_unsupported_extension():
    """Select the first non-empty supported image HDU in an opened FITS list."""
    empty_primary_image_hdu = fits.PrimaryHDU()
    unsupported_image_hdu = fits.ImageHDU(numpy.ones((2, 3, 4), dtype=numpy.float32))
    supported_image_hdu = fits.ImageHDU(numpy.ones((3, 4), dtype=numpy.float32))

    selected_image_hdu = select_supported_image_hdu([empty_primary_image_hdu, unsupported_image_hdu, supported_image_hdu])

    assert selected_image_hdu is supported_image_hdu
    with pytest.raises(ValueError, match="mono or RGB"):
        select_supported_image_hdu([empty_primary_image_hdu, unsupported_image_hdu])
