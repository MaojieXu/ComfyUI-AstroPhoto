"""Verify native matrix storage limits and precision-preserving FITS reads."""

from io import BytesIO
from types import SimpleNamespace

import numpy
import pytest
from astropy.io import fits

from astrophoto.core.config.preferences import RuntimePreviewSettings
from astrophoto.services.media.decoding.matrix import load_image_matrix, plan_matrix_import, write_image_matrix
from astrophoto.services.media.decoding.probing import probe_media_input
from astrophoto.services.media.preview import render_asset_preview, render_matrix_preview
from astrophoto.storage.media.staging import _StageBudgetWriter


def test_matrix_write_rejects_insufficient_budget_and_short_payload(tmp_path):
    source_file_path = tmp_path / "source.fit"
    fits.writeto(source_file_path, numpy.arange(48, dtype=numpy.float32).reshape(6, 8))
    matrix_import_plan = plan_matrix_import(probe_media_input(source_file_path, "image"), is_single_image=True)
    with pytest.raises(ValueError, match="byte budget"):
        write_image_matrix(
            source_file_path,
            matrix_import_plan,
            _StageBudgetWriter(BytesIO(), matrix_import_plan.estimated_output_bytes - 1),
        )

    output_buffer_stream = BytesIO()

    def write_short_chunk(output_chunk_payload):
        """Write all but the final byte of a matrix payload chunk.

        Args:
            output_chunk_payload: Header bytes or matrix memoryview to store.

        Returns:
            Number of bytes accepted by the output buffer.
        """
        if isinstance(output_chunk_payload, memoryview):
            assert output_chunk_payload.format == "B" and output_chunk_payload.nbytes == 192
            return output_buffer_stream.write(output_chunk_payload[:-1])
        return output_buffer_stream.write(output_chunk_payload)

    short_write_stream = SimpleNamespace(write=write_short_chunk)
    with pytest.raises(OSError, match="Incomplete matrix write"):
        write_image_matrix(source_file_path, matrix_import_plan, short_write_stream)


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
    output_buffer_stream = BytesIO()
    write_image_matrix(
        source_file_path,
        plan_matrix_import(probe_media_input(source_file_path, "image"), is_single_image=True),
        output_buffer_stream,
    )
    output_buffer_stream.seek(0)
    stored_pixel_matrix = load_image_matrix(output_buffer_stream)[0, :, :, 0]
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


@pytest.mark.parametrize(
    "primary_matrix_shape,sample_dtype_name",
    [((6, 8), "uint16"), ((3, 6, 8), "float32"), ((1, 6, 8), "int16")],
)
def test_npy_round_trip_preserves_primary_fits_samples_and_dtype(tmp_path, primary_matrix_shape, sample_dtype_name):
    """Preserve primary matrix samples, shape, and dtype through npy round trips."""
    source_file_path = tmp_path / "primary.fit"
    primary_pixel_array = numpy.arange(numpy.prod(primary_matrix_shape)).reshape(primary_matrix_shape).astype(sample_dtype_name)
    primary_pixel_array[..., -1, -1] = 65535 if sample_dtype_name == "uint16" else -1
    fits.HDUList(
        [
            fits.PrimaryHDU(primary_pixel_array),
            fits.ImageHDU(numpy.ones((2, 2), numpy.uint8)),
        ]
    ).writeto(source_file_path)
    matrix_import_plan = plan_matrix_import(probe_media_input(source_file_path, "image"), is_single_image=True)
    assert matrix_import_plan.import_media_action == "to_npy"
    output_buffer_stream = BytesIO()
    written_matrix_facts = write_image_matrix(source_file_path, matrix_import_plan, output_buffer_stream)
    assert written_matrix_facts.media_file_size_bytes == output_buffer_stream.tell()
    expected_buffer_stream = BytesIO()
    numpy.save(
        expected_buffer_stream,
        numpy.ascontiguousarray(primary_pixel_array.reshape(-1, 6, 8).transpose(1, 2, 0)[None]),
        allow_pickle=False,
    )
    assert output_buffer_stream.getvalue() == expected_buffer_stream.getvalue()
    output_buffer_stream.seek(0)
    stored_pixel_matrix = load_image_matrix(output_buffer_stream)
    assert stored_pixel_matrix.dtype == sample_dtype_name
    numpy.testing.assert_array_equal(
        stored_pixel_matrix[0].transpose(2, 0, 1),
        primary_pixel_array.reshape(-1, 6, 8),
    )
    output_buffer_stream.seek(0)
    rendered_preview_frame = render_matrix_preview(output_buffer_stream, RuntimePreviewSettings())
    assert (rendered_preview_frame.image_width_pixels, rendered_preview_frame.image_height_pixels) == (8, 6)
    with source_file_path.open("rb") as source_fits_stream:
        assert render_asset_preview(source_fits_stream, RuntimePreviewSettings()) == rendered_preview_frame
        assert not source_fits_stream.closed
    assert not output_buffer_stream.closed


def test_scaled_fits_requires_explicit_conversion_policy(tmp_path):
    source_file_path = tmp_path / "scaled.fit"
    scaled_primary_hdu = fits.PrimaryHDU(numpy.ones((8, 8), dtype=numpy.int16))
    scaled_primary_hdu.header["BSCALE"] = 0.125
    scaled_primary_hdu.writeto(source_file_path)
    assert plan_matrix_import(probe_media_input(source_file_path, "image"), is_single_image=True).import_media_action == "blocked"


@pytest.mark.parametrize(
    "stored_matrix_shape,trailing_file_bytes",
    [
        ((1, 2, 5, 1), b"extra"),
        ((2, 2, 5, 1), b""),
        ((1, 2, 5, 4), b""),
        ((1, 0, 5, 1), b""),
        ((2, 5, 1), b""),
    ],
)
def test_matrix_read_rejects_invalid_layout_or_trailing_bytes(stored_matrix_shape, trailing_file_bytes):
    """Keep caller ownership when rejecting a malformed stored image."""
    matrix_input_stream = BytesIO()
    numpy.save(matrix_input_stream, numpy.zeros(stored_matrix_shape, dtype=numpy.uint16), allow_pickle=False)
    matrix_input_stream.write(trailing_file_bytes)
    matrix_input_stream.seek(0)
    with pytest.raises(ValueError, match="Invalid image matrix"):
        load_image_matrix(matrix_input_stream)
    assert not matrix_input_stream.closed


def test_matrix_import_rejects_extra_planes_and_multiple_images(tmp_path):
    """Reject unsupported plane counts instead of silently truncating a cube."""
    for primary_plane_count in (1, 2, 4):
        source_file_path = tmp_path / f"{primary_plane_count}.fit"
        fits.writeto(source_file_path, numpy.zeros((primary_plane_count, 5, 8), numpy.float32))
        source_probe_result = probe_media_input(source_file_path, "image")
        assert plan_matrix_import(source_probe_result, is_single_image=True).import_media_action == (
            "to_npy" if primary_plane_count == 1 else "blocked"
        )
        assert plan_matrix_import(source_probe_result, is_single_image=False).import_media_action == "blocked"
