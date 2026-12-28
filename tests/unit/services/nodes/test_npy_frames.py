"""Check isolated NPY frame preparation and preview reading."""

import numpy
import pytest
from astropy.io import fits

from astrophoto.services.nodes.preview.frames import (
    PublishedMatrixFrameRecord,
    convert_fits_working_file,
    inspect_preview_input,
    open_fits_image,
    open_working_image_pixels,
)
from astrophoto.storage.nodes.matrices import write_node_image_matrix


@pytest.mark.parametrize("sample_data_type", [numpy.uint16, numpy.float32])
def test_node_frame_preserves_source_and_prepares_working_samples(tmp_path, sample_data_type):
    source_image_pixels = numpy.array([[[0], [1]], [[2], [3]]], dtype=sample_data_type)
    source_image_path = tmp_path / "source.npy"
    write_node_image_matrix(source_image_path, source_image_pixels)
    prepared_image_frame, required_conversion_bytes = inspect_preview_input(source_image_path)
    assert prepared_image_frame.working_pixel_dimensions == (2, 2)
    assert required_conversion_bytes > 0
    expected_image_pixels = source_image_pixels.astype(numpy.float32)
    if sample_data_type is numpy.uint16:
        expected_image_pixels /= 65535
    with open_working_image_pixels(source_image_path) as working_image_pixels:
        numpy.testing.assert_array_equal(working_image_pixels, expected_image_pixels)
        if sample_data_type is numpy.float32:
            assert isinstance(working_image_pixels, numpy.memmap)
            assert not working_image_pixels.flags.writeable
            source_memory_map = working_image_pixels._mmap
    if sample_data_type is numpy.float32:
        assert source_memory_map.closed
    with open_fits_image(source_image_path) as opened_image_frame:
        assert isinstance(opened_image_frame, PublishedMatrixFrameRecord)
        numpy.testing.assert_array_equal(opened_image_frame.published_matrix_pixels, expected_image_pixels[..., 0])
    numpy.testing.assert_array_equal(numpy.load(source_image_path, allow_pickle=False), source_image_pixels)


def test_node_matrix_can_prepare_temporary_fits(tmp_path):
    source_image_path = tmp_path / "source.npy"
    temporary_fits_path = tmp_path / "working.fits"
    source_image_pixels = numpy.array([[[0], [65535]]], dtype=numpy.uint16)
    write_node_image_matrix(source_image_path, source_image_pixels)
    convert_fits_working_file(source_image_path, temporary_fits_path)
    numpy.testing.assert_array_equal(fits.getdata(temporary_fits_path), numpy.array([[0, 1]], dtype=numpy.float32))
