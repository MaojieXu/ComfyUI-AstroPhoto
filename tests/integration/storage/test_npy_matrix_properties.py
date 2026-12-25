"""Exercise the FITS to NPY boundary with fresh files for every generated example."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy
from astropy.io import fits
from hypothesis import example, given, settings, strategies

from astrophoto.services.media.decoding.matrix import load_image_matrix, plan_matrix_import, write_image_matrix
from astrophoto.services.media.decoding.probing import probe_media_input


@settings(derandomize=True, max_examples=20, deadline=None)
@example(frame_height_pixels=2, frame_width_pixels=5, matrix_channel_count=3, uses_floating_pixels=True, starting_pixel_value=0)
@example(
    frame_height_pixels=5,
    frame_width_pixels=2,
    matrix_channel_count=1,
    uses_floating_pixels=False,
    starting_pixel_value=65535,
)
@given(
    frame_height_pixels=strategies.integers(2, 9),
    frame_width_pixels=strategies.integers(2, 11),
    matrix_channel_count=strategies.sampled_from([1, 3]),
    uses_floating_pixels=strategies.booleans(),
    starting_pixel_value=strategies.integers(0, 65535),
)
def test_matrix_roundtrip_preserves_channels_axes_and_source_precision(
    frame_height_pixels,
    frame_width_pixels,
    matrix_channel_count,
    uses_floating_pixels,
    starting_pixel_value,
):
    generated_ramp_values = (numpy.arange(frame_height_pixels * frame_width_pixels * matrix_channel_count) + starting_pixel_value) % 65536
    expected_pixel_values = (
        (generated_ramp_values.astype(numpy.float32) - 2) / 4
        if uses_floating_pixels
        else generated_ramp_values.astype(numpy.uint16)
    )
    expected_output_matrix = expected_pixel_values.reshape(
        1,
        frame_height_pixels,
        frame_width_pixels,
        matrix_channel_count,
    )
    source_matrix_pixels = (
        expected_output_matrix[0, :, :, 0] if matrix_channel_count == 1 else numpy.moveaxis(expected_output_matrix[0], -1, 0)
    )
    binary_output_stream = BytesIO()
    with TemporaryDirectory() as temporary_storage_directory:
        source_file_path = Path(temporary_storage_directory) / "frame.fits"
        fits.writeto(source_file_path, source_matrix_pixels)
        matrix_conversion_plan = plan_matrix_import(probe_media_input(source_file_path, "image"), is_single_image=True)

        written_media_facts = write_image_matrix(source_file_path, matrix_conversion_plan, binary_output_stream)
        binary_output_stream.seek(0)
        actual_loaded_matrix = load_image_matrix(binary_output_stream)

    assert written_media_facts.media_file_size_bytes == len(binary_output_stream.getbuffer())
    assert actual_loaded_matrix.dtype == expected_output_matrix.dtype
    numpy.testing.assert_array_equal(actual_loaded_matrix, expected_output_matrix)
