"""Check FITS output lifetime, and type rejection."""

import gc

import numpy
import pytest
from astropy.io import fits

from astrophoto_software.siril.adapter.image_bridge import _read_fits_output


@pytest.fixture(params=[1, 3], ids=["gray", "rgb"])
def source_bhwc_pixels(request) -> numpy.ndarray:
    """Build a non-square Float32 batch with distinct samples for every channel.

    Args:
        request: Pytest parameter selecting the gray or RGB layout.

    Returns:
        Single image in host batch, row, column and channel order.
    """
    image_channel_count = request.param
    return numpy.arange(5 * 7 * image_channel_count, dtype=numpy.float32).reshape(1, 5, 7, image_channel_count)


def test_result_outlives_session(tmp_path, source_bhwc_pixels):
    """Keep decoded FITS output arrays independent after the session directory is removed."""
    session_directory_path = tmp_path / "session"
    session_directory_path.mkdir()
    decoded_output_batches = []
    for generated_output_index in range(2):
        result_fits_file_path = (
            session_directory_path / f"result{generated_output_index}.fit"
        )
        fits.writeto(result_fits_file_path, (source_bhwc_pixels[0] + generated_output_index).transpose(2, 0, 1).squeeze())
        decoded_output_batches.append(
            _read_fits_output(result_fits_file_path, source_bhwc_pixels.shape)
        )
    session_directory_path.rmdir()
    numpy.testing.assert_array_equal(decoded_output_batches[0], source_bhwc_pixels)
    numpy.testing.assert_array_equal(decoded_output_batches[1], source_bhwc_pixels + 1)
    decoded_output_batches[1].fill(-3)
    retained_image_pixels = decoded_output_batches[0][0]
    decoded_output_batches.clear()
    numpy.testing.assert_array_equal(retained_image_pixels, source_bhwc_pixels[0])
    del retained_image_pixels
    gc.collect()
    assert list(tmp_path.iterdir()) == []


def test_read_fits_output_rejects_integer_pixels(tmp_path):
    """Reject integer sample FITS images when Float32 output is required."""
    integer_fits_file_path = tmp_path / "bad.fit"
    fits.writeto(integer_fits_file_path, numpy.zeros((5, 7), numpy.uint16))
    with pytest.raises(ValueError):
        _read_fits_output(integer_fits_file_path, (1, 5, 7, 1))
