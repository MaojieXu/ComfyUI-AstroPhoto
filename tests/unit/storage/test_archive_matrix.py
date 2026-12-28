"""Archive native samples, including nonfinite floats and signed zeros."""

import json

import numpy
import pytest

from astrophoto.storage.matrices import read_image_array
from astrophoto.storage.media.staging import write_image_directory


@pytest.mark.parametrize("sample_data_type", ["u1", "u2", "u4", "u8", "i1", "i2", "i4", "i8", "f2", "f4", "f8"])
def test_pco_archive_preserves_sample_bytes_and_channel_order(tmp_path, sample_data_type):
    """Require one Pco chunk with no outer Blosc stage and a bitwise round trip."""
    source_pixel_array = numpy.arange(3 * 5 * 7, dtype=sample_data_type).reshape(3, 5, 7)
    if source_pixel_array.dtype.kind == "f":
        source_pixel_array[0, 0, :4] = (-0.0, numpy.nan, numpy.inf, -numpy.inf)
    archive_frame_path = tmp_path / "archive.zarr"
    archive_frame_identity = write_image_directory(archive_frame_path, source_pixel_array, None, is_archive_frame=True)
    stored_image_fields = json.loads((archive_frame_path / "zarr.json").read_text(encoding="utf-8"))
    assert stored_image_fields["codecs"] == [{"name": "imagecodecs_pcodec", "configuration": {"level": 12}}]
    archived_image_array = read_image_array(archive_frame_path, archive_frame_identity)
    assert archived_image_array.dtype == source_pixel_array.dtype and archived_image_array.shape == (5, 7, 3)
    assert archived_image_array.tobytes() == numpy.moveaxis(source_pixel_array, 0, -1).tobytes()
