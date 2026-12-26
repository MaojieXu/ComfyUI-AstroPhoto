"""Exercise the on-disk image contract with an independent Zarr reader."""

import numpy
import pytest
import zarr

from astrophoto.storage.matrices import read_image_array
from astrophoto.storage.media.identity import MediaFileIdentity, delete_owned_file
from astrophoto.storage.media.staging import write_image_directory


@pytest.mark.parametrize("image_sample_type", ["uint8", "int16", "uint16", "uint32", "int64", "uint64", "float32", "float64"])
@pytest.mark.parametrize("source_image_shape", [(6, 9), (3, 6, 9), (4, 6, 9)])
def test_stored_array_preserves_numeric_samples_and_channel_order(tmp_path, image_sample_type, source_image_shape):
    image_directory_path = tmp_path / "M42.zarr"
    source_pixel_array = numpy.arange(numpy.prod(source_image_shape)).reshape(source_image_shape).astype(image_sample_type)
    if source_pixel_array.dtype.kind in "ui":
        source_pixel_array.flat[-1] = numpy.iinfo(image_sample_type).max
    else:
        source_pixel_array.flat[-1] = numpy.nan
    image_file_identity = write_image_directory(image_directory_path, source_pixel_array, None)
    assert MediaFileIdentity.decode_file_identity(image_file_identity.encode_file_identity()) == image_file_identity
    stored_image_array = zarr.open_array(store=image_directory_path, mode="r")
    assert stored_image_array.metadata.zarr_format == 3
    assert stored_image_array.shape == stored_image_array.chunks
    assert stored_image_array.nchunks_initialized == 1
    assert stored_image_array.compressors == (
        zarr.codecs.BloscCodec(cname="lz4", clevel=1, shuffle="bitshuffle", typesize=source_pixel_array.dtype.itemsize),
    )
    expected_pixel_matrix = source_pixel_array[..., None] if source_pixel_array.ndim == 2 else numpy.moveaxis(source_pixel_array, 0, -1)
    numpy.testing.assert_array_equal(stored_image_array[:], expected_pixel_matrix, strict=True)
    numpy.testing.assert_array_equal(read_image_array(image_directory_path, image_file_identity), expected_pixel_matrix, strict=True)
    delete_owned_file(image_directory_path, image_file_identity)
    assert not image_directory_path.exists()


@pytest.mark.parametrize("changed_part_name", ["zarr.json", "c.0.0.0", "unrelated.txt"])
def test_array_replacement_blocks_read_and_removal(tmp_path, changed_part_name):
    image_directory_path = tmp_path / "blank.zarr"
    source_pixel_array = numpy.zeros((4, 7), dtype=numpy.uint16)
    image_file_identity = write_image_directory(image_directory_path, source_pixel_array, None)
    assert (image_directory_path / "c.0.0.0").is_file()
    changed_part_path = image_directory_path / changed_part_name
    changed_part_path.write_bytes(b"unowned")
    with pytest.raises(ValueError):
        read_image_array(image_directory_path, image_file_identity)
    with pytest.raises(ValueError):
        delete_owned_file(image_directory_path, image_file_identity)
    assert changed_part_path.read_bytes() == b"unowned"


def test_missing_zero_chunk_is_never_filled(tmp_path):
    image_directory_path = tmp_path / "blank.zarr"
    image_file_identity = write_image_directory(image_directory_path, numpy.zeros((6, 3), dtype=numpy.uint16), None)
    (image_directory_path / "c.0.0.0").unlink()
    with pytest.raises(ValueError):
        read_image_array(image_directory_path, image_file_identity)
