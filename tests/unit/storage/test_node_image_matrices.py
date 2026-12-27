"""Verify independent node image matrix storage."""

import numpy
import pytest

from astrophoto.core.config.system import RUNTIME_DEFAULT_ZARR_SETTINGS
from astrophoto.storage.matrices import encode_image_array, write_staged_frame
from astrophoto.storage.media.identity import read_media_file_identity
from astrophoto.storage.nodes.matrices import open_node_image_matrix, write_node_image_from_zarr, write_node_image_matrix


@pytest.mark.parametrize("sample_data_type", [numpy.uint16, numpy.float32, numpy.float64, numpy.uint32])
def test_node_image_matrix_preserves_samples_and_releases_mapping(tmp_path, sample_data_type):
    source_image_pixels = numpy.asarray([[[0], [1]], [[2], [3]]], dtype=sample_data_type)
    destination_image_path = tmp_path / "frame.npy"
    write_node_image_matrix(destination_image_path, source_image_pixels)
    with open_node_image_matrix(destination_image_path) as mapped_image_pixels:
        assert mapped_image_pixels.dtype == source_image_pixels.dtype
        assert mapped_image_pixels.shape == source_image_pixels.shape
        assert not mapped_image_pixels.flags.writeable
        numpy.testing.assert_array_equal(mapped_image_pixels, source_image_pixels)
    destination_image_path.unlink()
    assert not destination_image_path.exists()


def test_node_image_matrix_rejects_object_samples(tmp_path):
    destination_image_path = tmp_path / "invalid.npy"
    with pytest.raises(ValueError):
        write_node_image_matrix(destination_image_path, numpy.asarray([[['unsafe']]], dtype=object))
    assert not destination_image_path.exists()


def test_node_image_matrix_preserves_multiplane_samples(tmp_path):
    source_image_pixels = numpy.arange(24, dtype=numpy.uint16).reshape(2, 3, 4)
    destination_image_path = tmp_path / "planes.npy"
    write_node_image_matrix(destination_image_path, source_image_pixels)
    with open_node_image_matrix(destination_image_path) as mapped_image_pixels:
        numpy.testing.assert_array_equal(mapped_image_pixels, source_image_pixels)


def test_node_image_from_zarr_preserves_float_samples(tmp_path):
    source_image_pixels = numpy.array([[[-0.25, 0.1, 1.5], [0.3, 0.4, 0.5]]], dtype=numpy.float32)
    source_image_path = tmp_path / "source.zarr"
    destination_image_path = tmp_path / "frame.npy"
    write_staged_frame(source_image_path, source_image_pixels, runtime_zarr_settings=RUNTIME_DEFAULT_ZARR_SETTINGS)
    expected_source_identity = read_media_file_identity(source_image_path, is_single_link_required=True)
    write_node_image_from_zarr(destination_image_path, source_image_path, expected_source_identity)
    with open_node_image_matrix(destination_image_path) as mapped_image_pixels:
        assert mapped_image_pixels.dtype == source_image_pixels.dtype
        numpy.testing.assert_array_equal(mapped_image_pixels, source_image_pixels)


@pytest.mark.parametrize("sample_data_type", [numpy.uint32, numpy.float64])
def test_node_image_from_zarr_preserves_multiplane_precision(tmp_path, sample_data_type):
    source_image_pixels = numpy.asarray([[[0, 1, 2, 3], [4, 5, 6, 7]]], dtype=sample_data_type)
    source_image_path = tmp_path / "source.zarr"
    source_image_path.mkdir()
    encoded_image_parts = encode_image_array(numpy.moveaxis(source_image_pixels, -1, 0), RUNTIME_DEFAULT_ZARR_SETTINGS)
    for image_part_name, image_part_buffer in encoded_image_parts.items():
        (source_image_path / image_part_name).write_bytes(image_part_buffer)
    source_file_identity = read_media_file_identity(source_image_path, is_single_link_required=True)
    destination_image_path = tmp_path / "frame.npy"
    write_node_image_from_zarr(destination_image_path, source_image_path, source_file_identity)
    with open_node_image_matrix(destination_image_path) as mapped_image_pixels:
        assert mapped_image_pixels.dtype == source_image_pixels.dtype
        numpy.testing.assert_array_equal(mapped_image_pixels, source_image_pixels)
