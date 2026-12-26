"""Verify native matrix storage limits and precision-preserving FITS reads."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.services.media.decoding.probing import probe_media_input


def test_private_primary_conversion_swaps_once_without_extra_image(tmp_path, monkeypatch):
    from astrophoto.services.media.decoding import fits as fits_pixel_decoder

    source_pixel_array = numpy.array([[-1.5, 2.5, numpy.nan], [-numpy.inf, numpy.inf, -0.0]], dtype=numpy.float32)
    source_file_path = tmp_path / "primary.fit"
    fits.writeto(source_file_path, source_pixel_array)
    native_pixel_converter = fits_pixel_decoder._build_native_pixels
    shared_memory_flags = []

    def record_native_conversion(decoder_pixel_array, **conversion_keyword_options):
        """Record whether native conversion shares the caller's array storage.

        Args:
            decoder_pixel_array: Pixel array allocated by the FITS decoder.
            conversion_keyword_options: Format options forwarded to the converter.

        Returns:
            Converted native pixel array.
        """
        converted_pixel_array = native_pixel_converter(decoder_pixel_array, **conversion_keyword_options)
        shared_memory_flags.append(numpy.shares_memory(decoder_pixel_array, converted_pixel_array))
        return converted_pixel_array

    monkeypatch.setattr(fits_pixel_decoder, "_build_native_pixels", record_native_conversion)
    stored_pixel_matrix = fits_pixel_decoder.read_media_pixels(
        source_file_path, probe_media_input(source_file_path, "image").media_probe_facts
    )
    numpy.testing.assert_array_equal(stored_pixel_matrix.view(numpy.uint32), source_pixel_array.view(numpy.uint32))
    numpy.testing.assert_array_equal(fits.getdata(source_file_path), source_pixel_array)
    assert shared_memory_flags == [True]


@pytest.mark.parametrize("conversion_case_name", ["view", "readonly", "other"])
def test_native_conversion_leaves_borrowed_storage_untouched(conversion_case_name):
    from astrophoto.services.media.decoding.fits import _build_native_pixels

    owned_pixel_array = numpy.array([1, 256, -300], dtype=numpy.dtype("int16").newbyteorder("S"))
    if conversion_case_name == "readonly":
        owned_pixel_array.flags.writeable = False
    native_pixel_array = _build_native_pixels(
        owned_pixel_array[1:] if conversion_case_name == "view" else owned_pixel_array,
        is_private_fits_array=conversion_case_name != "other",
    )
    assert native_pixel_array.dtype.isnative
    numpy.testing.assert_array_equal(
        native_pixel_array,
        [256, -300] if conversion_case_name == "view" else [1, 256, -300],
    )
    numpy.testing.assert_array_equal(owned_pixel_array, [1, 256, -300])
