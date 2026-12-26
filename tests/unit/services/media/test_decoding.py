"""Verify decoding capabilities, precision, bounds and stream inputs."""

import mmap
import struct
import warnings
from io import BytesIO
from pathlib import Path

import imagecodecs
import numpy
import pytest
import tifffile
from astropy.io import fits
from astropy.utils.exceptions import AstropyUserWarning
from PIL import Image, ImageCms
from tests.support.image_samples import write_palette_alpha_tiff, write_partial_apng, write_sixteen_bit_png

from astrophoto.services.media.decoding import (
    MediaConversionResult,
    MediaDecodeError,
    MediaProbeResult,
    convert_to_fits,
    list_decoder_capabilities,
    probe_media_input,
)
from astrophoto.services.media.decoding.formats import CAMERA_RAW_EXTENSIONS, detect_media_format


def convert_test_media(
    source_file_path: Path, destination_file_path: Path, *, max_decoded_bytes: int
) -> tuple[MediaProbeResult, MediaConversionResult]:
    """Probe one image, convert those exact facts and write the FITS test output.

    Args:
        source_file_path: Candidate media file to probe and convert.
        destination_file_path: Output FITS path written for test inspection.
        max_decoded_bytes: Maximum decoded pixel bytes allowed for conversion.

    Returns:
        The source probe and resulting FITS metadata for independent checks.
    """
    media_probe_result = probe_media_input(source_file_path, "image")
    media_conversion_result, converted_payload_bytes = convert_to_fits(
        source_file_path,
        media_probe_facts=media_probe_result.media_probe_facts,
        max_decoded_bytes=max_decoded_bytes,
    )
    destination_file_path.write_bytes(converted_payload_bytes)
    return media_probe_result, media_conversion_result


def create_test_ser_file(
    media_file_path: Path,
    *,
    image_width_pixels: int = 2,
    image_height_pixels: int = 2,
    video_frame_count: int = 1,
    sample_bit_depth: int = 8,
    color_model_identifier: int = 0,
    frame_payload_bytes: bytes | None = None,
) -> None:
    """Write one synthetic SER file with optional custom payload bytes.

    Args:
        media_file_path: Destination path for the synthetic SER file.
        image_width_pixels: Frame width in pixels.
        image_height_pixels: Frame height in pixels.
        video_frame_count: Declared frame count, including for truncated payloads.
        sample_bit_depth: Stored bit depth per sample.
        color_model_identifier: SER color model code.
        frame_payload_bytes: Optional payload replacing zero-filled frames.
    """
    ser_header_bytes = bytearray(178)
    ser_header_bytes[:14] = b"LUCAM-RECORDER"
    struct.pack_into(
        "<6I",
        ser_header_bytes,
        18,
        color_model_identifier,
        1,
        image_width_pixels,
        image_height_pixels,
        sample_bit_depth,
        video_frame_count,
    )
    image_channel_count = 3 if color_model_identifier in (100, 101) else 1
    bytes_per_sample = 1 if sample_bit_depth <= 8 else 2
    frame_size_bytes = image_width_pixels * image_height_pixels * image_channel_count * bytes_per_sample
    if frame_payload_bytes is None:
        frame_payload_bytes = bytes(frame_size_bytes * video_frame_count)
    media_file_path.write_bytes(bytes(ser_header_bytes) + frame_payload_bytes)


def create_test_avi_file(media_file_path: Path) -> None:
    """Write a minimal AVI RIFF container for format-probe tests.

    Args:
        media_file_path: Destination path for the synthetic AVI file.
    """
    avi_list_chunks = b"LIST" + struct.pack("<I", 4) + b"hdrl" + b"LIST" + struct.pack("<I", 4) + b"movi"
    media_file_path.write_bytes(b"RIFF" + struct.pack("<I", len(avi_list_chunks) + 4) + b"AVI " + avi_list_chunks)


def build_bmff_box(container_box_type: bytes, box_payload_bytes: bytes = b"") -> bytes:
    """Wrap one ISO BMFF box around optional payload bytes.

    Args:
        container_box_type: Four-byte box type such as ftyp or moov.
        box_payload_bytes: Optional payload bytes inside the box.
    """
    return struct.pack(">I", len(box_payload_bytes) + 8) + container_box_type + box_payload_bytes


def test_capabilities_match_decoder_support_boundaries():
    decoder_capability_lookup = {
        (
            decoder_capability_record.source_file_format,
            decoder_capability_record.asset_media_type,
        ): decoder_capability_record
        for decoder_capability_record in list_decoder_capabilities()
    }

    assert decoder_capability_lookup[("fits", "image")].import_support_status == "supported"
    assert decoder_capability_lookup[("jpeg", "image")].import_support_status == "conditional"
    assert decoder_capability_lookup[("nef", "image")].import_support_status == "conditional"
    assert decoder_capability_lookup[("heic", "image")].import_support_status == "unsupported"
    assert decoder_capability_lookup[("ser", "video")].import_support_status == "conditional"
    for media_format_name in ("avi", "mp4", "mov"):
        assert decoder_capability_lookup[(media_format_name, "video")].import_support_status == "conditional"
        assert decoder_capability_lookup[(media_format_name, "video")].internal_file_format == "ser"


@pytest.mark.parametrize(
    "file_header_bytes,original_file_suffix,expected_file_format",
    [
        (b"II*\x00", ".dng", "dng"),
        (b"II*\x00", ".tif", "tiff"),
        (b"\x00\x00\x00\x18ftypcrx ", ".cr3", "cr3"),
        (b"\x00\x00\x00\x18ftypavif", ".mp4", "avif"),
        (b"RIFF....WEBP", ".raw", "webp"),
        (b"RIFF....AVI ", ".raw", "avi"),
        (b"SIMPLE  ", ".dng", "fits"),
    ],
)
def test_format_detection_respects_camera_and_container_precedence(file_header_bytes, original_file_suffix, expected_file_format):
    """Distinguish camera formats from containers without masking explicit signatures."""
    assert detect_media_format(file_header_bytes, original_file_suffix) == expected_file_format


def test_fits_probe_reads_primary_structure_without_changing_source(tmp_path):
    source_file_path = tmp_path / "frame.fit"
    source_pixel_array = numpy.arange(20, dtype=numpy.uint16).reshape(4, 5)
    fits_header_mapping = fits.Header({"BAYERPAT": "RGGB", "BZERO": 32768, "BSCALE": 1})
    fits.PrimaryHDU(source_pixel_array, header=fits_header_mapping).writeto(source_file_path)
    original_file_bytes = source_file_path.read_bytes()

    media_probe_result = probe_media_input(source_file_path, "image")

    assert media_probe_result.import_media_action == "to_fits"
    assert media_probe_result.source_file_format == media_probe_result.internal_file_format == "fits"
    assert media_probe_result.media_probe_facts is not None
    assert (
        media_probe_result.media_probe_facts.image_width_pixels,
        media_probe_result.media_probe_facts.image_height_pixels,
        media_probe_result.media_probe_facts.image_channel_count,
    ) == (5, 4, 1)
    assert media_probe_result.media_probe_facts.pixel_value_representation == "mono"
    assert media_probe_result.media_probe_facts.sample_data_type == "uint16" and media_probe_result.media_probe_facts.sample_bit_depth == 16
    assert source_file_path.read_bytes() == original_file_bytes


@pytest.mark.parametrize(
    "sample_dtype_name,scaling_bscale_value,scaling_bzero_value,should_include_blank_card",
    [("int16", 0.5, 100.0, True), ("float32", 2.0, -10.0, False)],
)
def test_fits_nonstandard_scaling_and_blank_preserve_raw_samples(
    tmp_path, sample_dtype_name, scaling_bscale_value, scaling_bzero_value, should_include_blank_card
):
    source_file_path = tmp_path / "scaled.fit"
    destination_file_path = tmp_path / "scaled.fits"
    source_pixel_array = numpy.array([-32768, -2, 0, 1, 42, 32767], dtype=sample_dtype_name).reshape(2, 3)
    fits_hdu_record = fits.PrimaryHDU(source_pixel_array)
    fits_hdu_record.header["BSCALE"] = scaling_bscale_value
    fits_hdu_record.header["BZERO"] = scaling_bzero_value
    if should_include_blank_card:
        fits_hdu_record.header["BLANK"] = 0
    fits_hdu_record.writeto(source_file_path)

    media_probe_result, media_conversion_result = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert media_probe_result.import_media_action == "to_fits" and media_probe_result.is_media_supported
    assert media_probe_result.source_sample_bit_depth == source_pixel_array.dtype.itemsize * 8
    assert media_probe_result.media_probe_facts is not None and media_probe_result.media_probe_facts.sample_data_type == sample_dtype_name
    assert media_conversion_result.media_probe_facts.sample_bit_depth == source_pixel_array.dtype.itemsize * 8
    assert media_conversion_result.media_probe_facts.sample_data_type == sample_dtype_name
    with fits.open(destination_file_path) as fits_hdu_list:
        assert numpy.array_equal(fits_hdu_list[0].data, source_pixel_array)
        assert not {"BSCALE", "BZERO", "BLANK"} & set(fits_hdu_list[0].header)


def test_fits_standard_unsigned_with_blank_preserves_unsigned_samples(tmp_path):
    source_file_path = tmp_path / "unsigned.fit"
    destination_file_path = tmp_path / "unsigned.fits"
    source_pixel_array = numpy.array([[0, 1, 32768, 65535]], dtype=numpy.uint16)
    fits_hdu_record = fits.PrimaryHDU(source_pixel_array)
    fits_hdu_record.header["BLANK"] = 0
    fits_hdu_record.writeto(source_file_path)

    media_probe_result, _ = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert media_probe_result.import_media_action == "to_fits" and media_probe_result.is_media_supported
    assert media_probe_result.media_probe_facts is not None and media_probe_result.media_probe_facts.sample_data_type == "uint16"
    with fits.open(destination_file_path) as fits_hdu_list:
        assert numpy.array_equal(fits_hdu_list[0].data, source_pixel_array)
        assert "BLANK" not in fits_hdu_list[0].header


def test_truncated_fits_payload_is_blocked(tmp_path):
    source_file_path = tmp_path / "truncated.fit"
    fits.PrimaryHDU(numpy.ones((8, 8), dtype=numpy.uint16)).writeto(source_file_path)
    source_file_path.write_bytes(source_file_path.read_bytes()[:-1])

    with pytest.warns(AstropyUserWarning, match="truncated"):
        media_probe_result = probe_media_input(source_file_path, "image")

    assert media_probe_result.import_media_action == "blocked"
    assert media_probe_result.probe_blocker_codes == ("invalid_fits_payload",)


def test_unmarked_fits_cube_is_not_assumed_to_be_rgb(tmp_path):
    source_file_path = tmp_path / "cube.fit"
    fits.PrimaryHDU(numpy.ones((3, 4, 5), dtype=numpy.uint16)).writeto(source_file_path)

    media_probe_facts = probe_media_input(source_file_path, "image").media_probe_facts

    assert (media_probe_facts.image_width_pixels, media_probe_facts.image_height_pixels) == (5, 4)
    assert media_probe_facts.image_channel_count == 3
    assert media_probe_facts.pixel_value_representation == "unknown"


@pytest.mark.parametrize("pillow_image_mode", ["L", "RGB", "RGBA"])
def test_png_conversion_preserves_decoded_array_and_alpha(tmp_path, pillow_image_mode):
    source_file_path = tmp_path / "sample.png"
    destination_file_path = tmp_path / "sample.fits"
    if pillow_image_mode == "L":
        source_pixel_array = numpy.arange(12, dtype=numpy.uint8).reshape(3, 4)
    else:
        image_channel_count = 3 if pillow_image_mode == "RGB" else 4
        source_pixel_array = numpy.arange(3 * 4 * image_channel_count, dtype=numpy.uint8).reshape(3, 4, image_channel_count)
    Image.fromarray(source_pixel_array, mode=pillow_image_mode).save(source_file_path)

    media_probe_result, media_conversion_result = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert media_probe_result.import_media_action == "to_fits" and media_probe_result.is_media_supported
    assert media_probe_result.estimated_decoded_bytes == source_pixel_array.nbytes
    assert media_probe_result.estimated_output_bytes == 5760
    assert media_conversion_result.media_probe_facts.media_file_format == "fits"
    assert media_conversion_result.media_probe_facts.pixel_value_representation == ("mono" if pillow_image_mode == "L" else "unknown")
    assert media_conversion_result.media_probe_facts.image_channel_count == (
        4 if pillow_image_mode == "RGBA" else 1 if pillow_image_mode == "L" else 3
    )
    with fits.open(destination_file_path) as fits_hdu_list:
        actual_pixel_array = fits_hdu_list[0].data
        if pillow_image_mode in {"RGB", "RGBA"}:
            actual_pixel_array = numpy.moveaxis(actual_pixel_array, 0, -1)
        assert numpy.array_equal(actual_pixel_array, source_pixel_array)


def test_png_sixteen_bit_preserves_low_bits(tmp_path):
    source_file_path = tmp_path / "sixteen.png"
    destination_file_path = tmp_path / "sixteen.fits"
    source_pixel_array = numpy.arange(12, dtype=numpy.uint16).reshape(3, 4) * 3000
    Image.fromarray(source_pixel_array).save(source_file_path)

    _, media_conversion_result = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert media_conversion_result.media_probe_facts.sample_bit_depth == 16
    with fits.open(destination_file_path) as fits_hdu_list:
        assert numpy.array_equal(fits_hdu_list[0].data, source_pixel_array)


def test_write_matrix_accepts_binary_stream_without_closing_caller_handle(tmp_path):
    from astrophoto.services.media.decoding.matrix import plan_matrix_import, write_image_matrix

    source_file_path = tmp_path / "streamed.fit"
    source_pixel_array = numpy.arange(12, dtype=numpy.uint16).reshape(3, 4)
    fits.writeto(source_file_path, source_pixel_array)
    matrix_import_plan = plan_matrix_import(
        probe_media_input(source_file_path, "image"),
        is_single_image=True,
    )

    with source_file_path.open("rb") as source_stream_handle:
        stored_matrix_facts = write_image_matrix(
            source_stream_handle,
            matrix_import_plan,
            BytesIO(),
        )
        assert not source_stream_handle.closed
        source_stream_handle.seek(0)
        assert source_stream_handle.read() == source_file_path.read_bytes()

    assert stored_matrix_facts.sample_bit_depth == 16 and stored_matrix_facts.sample_data_type == "uint16"


@pytest.mark.parametrize("raster_decoder_case", ["png16", "tiff", "pillow"])
def test_raster_conversion_from_binary_stream_leaves_caller_handle_open(tmp_path, raster_decoder_case):
    source_file_path = tmp_path / f"stream.{'png' if raster_decoder_case == 'pillow' else raster_decoder_case}"
    if raster_decoder_case == "png16":
        source_pixel_array = numpy.arange(12, dtype=numpy.uint16).reshape(3, 4) * 1000
        write_sixteen_bit_png(source_file_path, 0, source_pixel_array)
    elif raster_decoder_case == "tiff":
        source_pixel_array = numpy.arange(12, dtype=numpy.uint16).reshape(3, 4) * 1000
        tifffile.imwrite(source_file_path, source_pixel_array, photometric="minisblack")
    else:
        source_pixel_array = numpy.arange(12, dtype=numpy.uint8).reshape(3, 4)
        Image.fromarray(source_pixel_array, mode="L").save(source_file_path)
    media_probe_result = probe_media_input(source_file_path, "image")
    assert media_probe_result.media_probe_facts is not None

    with source_file_path.open("rb") as source_stream_handle:
        media_conversion_result, converted_payload_bytes = convert_to_fits(
            source_stream_handle,
            media_probe_facts=media_probe_result.media_probe_facts,
            max_decoded_bytes=4096,
        )
        assert not source_stream_handle.closed
        source_stream_handle.seek(0)
        assert source_stream_handle.read() == source_file_path.read_bytes()

    assert media_conversion_result.media_probe_facts.media_file_size_bytes == len(converted_payload_bytes)
    with fits.open(BytesIO(converted_payload_bytes)) as fits_hdu_list:
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, source_pixel_array)


def test_icc_profile_is_not_copied(tmp_path):
    source_file_path = tmp_path / "profiled.png"
    destination_file_path = tmp_path / "profiled.fits"
    source_rgb_image = Image.fromarray(numpy.arange(12, dtype=numpy.uint8).reshape(2, 2, 3), mode="RGB")
    icc_profile_bytes = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    source_rgb_image.save(source_file_path, icc_profile=icc_profile_bytes)

    _, media_conversion_result = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert "icc_profile" not in str(media_conversion_result)
    with fits.open(destination_file_path) as fits_hdu_list:
        assert len(fits_hdu_list) == 1 and "APPIX" not in fits_hdu_list[0].header


def test_tiff_multipage_imports_first_page_only(tmp_path):
    source_file_path = tmp_path / "stack.tif"
    tifffile.imwrite(source_file_path, numpy.ones((3, 4), dtype=numpy.uint16), append=True)
    tifffile.imwrite(source_file_path, numpy.full((3, 4), 2, dtype=numpy.uint16), append=True)

    destination_file_path = tmp_path / "stack.fits"
    media_probe_result, _ = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=24)
    assert media_probe_result.probe_warning_codes == ("first_page_only",)
    numpy.testing.assert_array_equal(fits.getdata(destination_file_path), numpy.ones((3, 4), dtype=numpy.uint16))


@pytest.mark.parametrize("media_filename_suffix", ["png", "webp"])
def test_animation_imports_first_frame_and_warns(tmp_path, media_filename_suffix):
    source_file_path = tmp_path / f"animation.{media_filename_suffix}"
    first_animation_frame = Image.new("RGB", (5, 4), (30, 80, 120))
    first_animation_frame.save(
        source_file_path, save_all=True, append_images=[Image.new("RGB", first_animation_frame.size)], lossless=True, duration=100
    )
    destination_file_path = tmp_path / "frame.fits"
    media_probe_result, _ = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=60)
    assert media_probe_result.probe_warning_codes == ("first_frame_only",)
    numpy.testing.assert_array_equal(fits.getdata(destination_file_path), numpy.moveaxis(numpy.asarray(first_animation_frame), -1, 0))


def test_apng_default_image_is_not_an_animation_frame(tmp_path):
    source_file_path = tmp_path / "poster.png"
    first_animation_frame = Image.new("RGB", (5, 4), (30, 80, 120))
    default_poster_image = Image.new("RGB", first_animation_frame.size)
    default_poster_image.save(
        source_file_path,
        save_all=True,
        default_image=True,
        append_images=[first_animation_frame, default_poster_image],
        duration=100,
    )
    destination_file_path = tmp_path / "frame.fits"
    convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=60)
    numpy.testing.assert_array_equal(fits.getdata(destination_file_path), numpy.moveaxis(numpy.asarray(first_animation_frame), -1, 0))


def test_pillow_warning_is_not_promoted_but_error_blocks(tmp_path, monkeypatch):
    source_file_path = tmp_path / "sample.png"
    Image.new("L", (4, 4)).save(source_file_path)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)
    with pytest.warns(Image.DecompressionBombWarning):
        convert_test_media(source_file_path, tmp_path / "frame.fits", max_decoded_bytes=16)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 5)
    assert probe_media_input(source_file_path, "image").probe_blocker_codes == ("unreadable",)


def test_original_filename_is_used_for_image_and_video_warnings(tmp_path):
    source_file_path = tmp_path / "upload"
    Image.new("L", (4, 4)).save(source_file_path, format="PNG")
    assert not probe_media_input(source_file_path, "image", original_file_name="image.png").probe_warning_codes
    create_test_ser_file(source_file_path)
    assert not probe_media_input(source_file_path, "video", original_file_name="video.ser").probe_warning_codes
    assert probe_media_input(source_file_path, "video", original_file_name="video.mp4").probe_warning_codes == (
        "extension_content_mismatch",
    )


def test_tiff_conversion_preserves_16_bit_channel_order(tmp_path):
    source_file_path = tmp_path / "rgb16.tif"
    destination_file_path = tmp_path / "rgb16.fits"
    source_pixel_array = numpy.arange(3 * 4 * 3, dtype=numpy.uint16).reshape(3, 4, 3) * 100
    tifffile.imwrite(source_file_path, source_pixel_array, photometric="rgb")

    _, media_conversion_result = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert media_conversion_result.media_probe_facts.sample_bit_depth == 16
    assert media_conversion_result.media_probe_facts.pixel_value_representation == "unknown"
    with fits.open(destination_file_path) as fits_hdu_list:
        actual_pixel_array = numpy.moveaxis(fits_hdu_list[0].data, 0, -1)
        assert numpy.array_equal(actual_pixel_array, source_pixel_array)


def test_tiff_float16_widens_losslessly_to_float32(tmp_path):
    source_file_path = tmp_path / "float16.tif"
    destination_file_path = tmp_path / "float16.fits"
    source_pixel_array = numpy.array(
        [0.0, -0.0, numpy.finfo(numpy.float16).smallest_subnormal, 1.5, 65504.0, numpy.inf, -numpy.inf, numpy.nan],
        dtype=numpy.float16,
    ).reshape(2, 4)
    tifffile.imwrite(source_file_path, source_pixel_array, photometric="minisblack")

    media_probe_result, media_conversion_result = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert media_probe_result.import_media_action == "to_fits" and media_probe_result.is_media_supported
    assert media_probe_result.source_sample_bit_depth == 16
    assert media_probe_result.media_probe_facts is not None and media_probe_result.media_probe_facts.sample_data_type == "float32"
    assert media_probe_result.estimated_decoded_bytes == source_pixel_array.astype(numpy.float32).nbytes
    assert (
        media_conversion_result.media_probe_facts.sample_bit_depth == 32
        and media_conversion_result.media_probe_facts.sample_data_type == "float32"
    )
    with fits.open(destination_file_path) as fits_hdu_list:
        actual_pixel_array = fits_hdu_list[0].data
        assert actual_pixel_array.dtype.name == "float32"
        numpy.testing.assert_array_equal(actual_pixel_array, source_pixel_array.astype(numpy.float32))


def build_test_palette(palette_sample_dtype: numpy.dtype) -> numpy.ndarray:
    """Make four distinguishable low-bit colors for an eight-bit TIFF index.

    Args:
        palette_sample_dtype: Native or explicit little-endian unsigned 16-bit dtype.
    """
    palette_color_map = numpy.zeros((3, 256), dtype=palette_sample_dtype)
    palette_color_map[:, 0] = [0x1234, 0x2345, 0x3456]
    palette_color_map[:, 1] = [0x1235, 0x2346, 0x3457]
    palette_color_map[:, 2] = [0x1236, 0x2347, 0x3458]
    palette_color_map[:, 3] = [0x1237, 0x2348, 0x3459]
    return palette_color_map


def test_tiff_palette_expands_to_lossless_uint16_rgb(tmp_path):
    source_file_path = tmp_path / "palette.tif"
    destination_file_path = tmp_path / "palette.fits"
    pixel_index_grid = numpy.array([[0, 1], [2, 3]], dtype=numpy.uint8)
    palette_color_map = build_test_palette(numpy.dtype(numpy.uint16))
    tifffile.imwrite(source_file_path, pixel_index_grid, photometric="palette", colormap=palette_color_map)

    media_probe_result, media_conversion_result = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert media_probe_result.import_media_action == "to_fits" and media_probe_result.is_media_supported
    assert media_probe_result.source_sample_bit_depth == 8
    assert media_probe_result.media_probe_facts is not None
    assert (
        media_probe_result.media_probe_facts.image_channel_count,
        media_probe_result.media_probe_facts.sample_bit_depth,
        media_probe_result.media_probe_facts.sample_data_type,
    ) == (3, 16, "uint16")
    assert (
        media_conversion_result.media_probe_facts.image_channel_count == 3
        and media_conversion_result.media_probe_facts.sample_bit_depth == 16
    )
    with fits.open(destination_file_path) as fits_hdu_list:
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, palette_color_map[:, pixel_index_grid])


@pytest.mark.parametrize("sample_dtype_name,palette_entry_count", [("<u4", 256), ("<u2", 257)])
def test_palette_rejects_wrong_type_or_size(tmp_path, sample_dtype_name, palette_entry_count):
    source_file_path = tmp_path / "invalid.tif"
    palette_color_values = numpy.zeros((3, palette_entry_count), dtype=sample_dtype_name)
    if palette_color_values.itemsize == 4:
        palette_color_values[0, 0] = 65536
    write_palette_alpha_tiff(source_file_path, palette_color_values)
    assert probe_media_input(source_file_path, "image").probe_blocker_codes == ("pixel_mode_not_supported",)


def test_tiff_palette_with_alpha_expands_to_uint16_rgba(tmp_path):
    source_file_path = tmp_path / "palette-alpha.tif"
    destination_file_path = tmp_path / "palette-alpha.fits"
    palette_color_map = build_test_palette(numpy.dtype("<u2"))
    pixel_index_grid, alpha_pixel_array = write_palette_alpha_tiff(source_file_path, palette_color_map)
    media_probe_result, media_conversion_result = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert media_probe_result.import_media_action == "to_fits" and media_probe_result.is_media_supported
    assert media_probe_result.source_sample_bit_depth == 8
    assert media_probe_result.media_probe_facts is not None
    assert (
        media_probe_result.media_probe_facts.image_channel_count,
        media_probe_result.media_probe_facts.sample_bit_depth,
        media_probe_result.media_probe_facts.sample_data_type,
    ) == (4, 16, "uint16")
    assert media_conversion_result.media_probe_facts.image_channel_count == 4
    expected_pixel_array = numpy.concatenate(
        (palette_color_map[:, pixel_index_grid], alpha_pixel_array.astype(numpy.uint16)[None, ...]), axis=0
    )
    with fits.open(destination_file_path) as fits_hdu_list:
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, expected_pixel_array)


def test_planar_tiff_palette_keeps_alpha_separate_from_color_indices():
    """Preserve a non-square planar page and reject a layout change at decode."""
    from types import SimpleNamespace

    from astrophoto.services.media.decoding.raster import _read_palette_pixels

    palette_color_map = build_test_palette(numpy.dtype(numpy.uint16))
    pixel_index_grid = numpy.array([[0, 1, 2], [3, 2, 0]], dtype=numpy.uint8)
    alpha_channel_array = numpy.array([[255, 64, 0], [1, 2, 3]], dtype=numpy.uint8)
    planar_tiff_page = SimpleNamespace(
        axes="SYX",
        extrasamples=(tifffile.EXTRASAMPLE.UNASSALPHA,),
        colormap=palette_color_map,
        asarray=lambda: numpy.stack((pixel_index_grid, alpha_channel_array)),
    )
    decoded_pixel_array = _read_palette_pixels(planar_tiff_page)
    assert decoded_pixel_array.dtype == numpy.uint16
    assert decoded_pixel_array.flags.c_contiguous
    numpy.testing.assert_array_equal(decoded_pixel_array[:3], palette_color_map[:, pixel_index_grid])
    numpy.testing.assert_array_equal(decoded_pixel_array[3], alpha_channel_array)
    planar_tiff_page.axes = "YXS"
    with pytest.raises(MediaDecodeError, match="tiff_axes_not_supported"):
        _read_palette_pixels(planar_tiff_page)


def test_multichannel_raw_rejected_before_copy(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    import rawpy
    from tests.support.image_samples import write_camera_raw_dng

    source_file_path = tmp_path / "multi.dng"
    write_camera_raw_dng(source_file_path)
    media_probe_facts = probe_media_input(source_file_path, "image").media_probe_facts
    visible_raw_image = SimpleNamespace(ndim=3, copy=lambda: pytest.fail("Unexpected multi-channel copy"))
    monkeypatch.setattr(rawpy, "imread", lambda _: nullcontext(SimpleNamespace(raw_image_visible=visible_raw_image)))
    with pytest.raises(MediaDecodeError, match="raw_layout_unsupported"):
        convert_to_fits(source_file_path, media_probe_facts=media_probe_facts, max_decoded_bytes=1024**2)


def test_expanded_raw_extensions_route_to_libraw(tmp_path):
    image_source_formats = {
        decoder_capability_record.source_file_format
        for decoder_capability_record in list_decoder_capabilities()
        if decoder_capability_record.asset_media_type == "image"
    }
    assert {camera_raw_extension[1:] for camera_raw_extension in CAMERA_RAW_EXTENSIONS} <= image_source_formats
    for camera_raw_extension in (".3fr", ".ari", ".erf", ".kdc", ".mrw", ".x3f"):
        source_file_path = tmp_path / f"capture{camera_raw_extension}"
        source_file_path.write_bytes(b"not a decodable raw")
        media_probe_result = probe_media_input(source_file_path, "image")
        assert media_probe_result.source_file_format == camera_raw_extension[1:]
        assert media_probe_result.import_media_action == "blocked" and media_probe_result.probe_blocker_codes == ("raw_not_supported",)


def test_probe_does_not_change_process_warning_filters(tmp_path):
    source_file_path = tmp_path / "small.png"
    Image.fromarray(numpy.zeros((2, 2), dtype=numpy.uint8), mode="L").save(source_file_path)
    original_warning_filters = tuple(warnings.filters)

    media_probe_result = probe_media_input(source_file_path, "image")

    assert media_probe_result.import_media_action == "to_fits"
    assert tuple(warnings.filters) == original_warning_filters


def test_ser_is_planned_for_standardization(tmp_path):
    ser_file_path = tmp_path / "capture.ser"
    create_test_ser_file(ser_file_path)

    media_probe_result = probe_media_input(ser_file_path, "video")
    assert media_probe_result.import_media_action == "to_ser" and media_probe_result.source_file_format == "ser"
    assert media_probe_result.estimated_output_bytes == ser_file_path.stat().st_size


def test_ser_header_probe_does_not_scan_every_frame(tmp_path):
    broken_ser_path = tmp_path / "broken.ser"
    create_test_ser_file(broken_ser_path, frame_payload_bytes=b"\x00")
    media_probe_result = probe_media_input(broken_ser_path, "video")
    assert media_probe_result.import_media_action == "blocked" and media_probe_result.probe_blocker_codes == ("invalid_ser_payload_size",)

    multi_frame_ser_path = tmp_path / "many-frames.ser"
    create_test_ser_file(multi_frame_ser_path, video_frame_count=10_001)
    multi_frame_probe = probe_media_input(multi_frame_ser_path, "video")
    assert multi_frame_probe.import_media_action == "to_ser"
    assert multi_frame_probe.media_probe_facts.media_format_properties["frame_count"] == 10_001


def test_ser_twelve_bit_samples_use_two_byte_storage(tmp_path):
    source_file_path = tmp_path / "twelve-bit.ser"
    create_test_ser_file(source_file_path, sample_bit_depth=12)

    media_probe_result = probe_media_input(source_file_path, "video")

    assert media_probe_result.import_media_action == "to_ser"
    assert media_probe_result.media_probe_facts is not None
    assert media_probe_result.media_probe_facts.sample_bit_depth == 12
    assert media_probe_result.media_probe_facts.media_format_properties["frame_count"] == 1


def test_avi_mp4_and_mov_are_not_accepted_from_container_signature_alone(tmp_path):
    avi_file_path = tmp_path / "capture.avi"
    mp4_file_path = tmp_path / "capture.mp4"
    mov_file_path = tmp_path / "capture.mov"
    create_test_avi_file(avi_file_path)
    mp4_file_path.write_bytes(build_bmff_box(b"ftyp", b"isom\x00\x00\x00\x00isom") + build_bmff_box(b"moov"))
    mov_file_path.write_bytes(build_bmff_box(b"ftyp", b"qt  \x00\x00\x00\x00qt  ") + build_bmff_box(b"moov"))

    for source_file_path in (avi_file_path, mp4_file_path, mov_file_path):
        media_probe_result = probe_media_input(source_file_path, "video")
        assert media_probe_result.import_media_action == "blocked"
        assert media_probe_result.probe_blocker_codes == ("video_track_and_codec_not_verified",)


def test_video_signature_does_not_make_it_an_image(tmp_path):
    source_file_path = tmp_path / "capture.ser"
    create_test_ser_file(source_file_path)

    media_probe_result = probe_media_input(source_file_path, "image")

    assert media_probe_result.import_media_action == "blocked" and media_probe_result.probe_blocker_codes == ("wrong_media_type",)


def test_invalid_raw_and_unsupported_heif_are_blocked(tmp_path):
    raw_media_path = tmp_path / "capture.nef"
    heif_file_path = tmp_path / "capture.heic"
    raw_media_path.write_bytes(b"not decoded")
    heif_file_path.write_bytes(b"ftypheic not decoded")

    assert probe_media_input(raw_media_path, "image").probe_blocker_codes == ("raw_not_supported",)
    assert probe_media_input(heif_file_path, "image").probe_blocker_codes == ("heif_decoder_not_installed",)


def test_decode_budget_is_checked_before_conversion(tmp_path):
    source_file_path = tmp_path / "sample.png"
    destination_file_path = tmp_path / "sample.fits"
    Image.fromarray(numpy.zeros((20, 20), dtype=numpy.uint8), mode="L").save(source_file_path)

    with pytest.raises(MediaDecodeError, match="decoded_memory_limit"):
        convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=10)
    assert not destination_file_path.exists()


def test_decode_budget_boundary_accepts_exact_size_and_rejects_one_byte_short(tmp_path):
    source_file_path = tmp_path / "boundary.fit"
    source_pixel_array = numpy.arange(24, dtype=numpy.uint16).reshape(4, 6)
    fits.writeto(source_file_path, source_pixel_array)
    media_probe_result = probe_media_input(source_file_path, "image")
    assert media_probe_result.media_probe_facts is not None

    media_conversion_result, converted_payload_bytes = convert_to_fits(
        source_file_path,
        media_probe_facts=media_probe_result.media_probe_facts,
        max_decoded_bytes=media_probe_result.media_probe_facts.estimated_decoded_bytes,
    )
    with fits.open(BytesIO(converted_payload_bytes)) as fits_hdu_list:
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, source_pixel_array)

    assert media_conversion_result.media_probe_facts.media_file_size_bytes == len(converted_payload_bytes)
    with pytest.raises(MediaDecodeError, match="decoded_memory_limit"):
        convert_to_fits(
            source_file_path,
            media_probe_facts=media_probe_result.media_probe_facts,
            max_decoded_bytes=media_probe_result.media_probe_facts.estimated_decoded_bytes - 1,
        )


@pytest.mark.parametrize(
    "color_model_identifier,image_channel_count",
    [(2, 3), (4, 2), (6, 4)],
)
def test_high_precision_color_png_preserves_channels_and_low_bits(tmp_path, color_model_identifier, image_channel_count):
    media_file_path = tmp_path / "precision.png"
    source_pixel_array = numpy.array([[0x1234, 0x2345, 0x3456, 0x4567], [0x1235, 0x2346, 0x3457, 0x4568]], dtype=numpy.uint16)[
        :, :image_channel_count
    ].reshape(1, 2, image_channel_count)
    write_sixteen_bit_png(media_file_path, color_model_identifier, source_pixel_array)

    destination_file_path = tmp_path / "precision.fits"
    media_probe_result, media_conversion_result = convert_test_media(media_file_path, destination_file_path, max_decoded_bytes=4096)

    assert media_probe_result.import_media_action == "to_fits" and media_probe_result.is_media_supported
    assert media_probe_result.media_probe_facts is not None
    assert (
        media_probe_result.media_probe_facts.image_channel_count,
        media_probe_result.media_probe_facts.sample_bit_depth,
        media_probe_result.media_probe_facts.sample_data_type,
    ) == (image_channel_count, 16, "uint16")
    assert (
        media_conversion_result.media_probe_facts.image_channel_count == image_channel_count
        and media_conversion_result.media_probe_facts.sample_bit_depth == 16
    )
    with fits.open(destination_file_path) as fits_hdu_list:
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, numpy.moveaxis(source_pixel_array, -1, 0))


def test_16_bit_rgb_png_transparency_expands_to_rgba(tmp_path):
    source_file_path = tmp_path / "transparent.png"
    destination_file_path = tmp_path / "transparent.fits"
    source_rgb_array = numpy.array([0x1234, 0x1234, 0x1234, 0x1235, 0x1234, 0x1234], dtype=numpy.uint16).reshape(1, 2, 3)
    write_sixteen_bit_png(source_file_path, 2, source_rgb_array, struct.pack(">HHH", 0x1234, 0x1234, 0x1234))

    media_probe_result, _ = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert (
        media_probe_result.import_media_action == "to_fits"
        and media_probe_result.media_probe_facts is not None
        and media_probe_result.media_probe_facts.image_channel_count == 4
    )
    expected_pixel_array = numpy.array(
        [
            [[0x1234, 0x1234, 0x1234, 0], [0x1235, 0x1234, 0x1234, 65535]],
        ],
        dtype=numpy.uint16,
    )
    with fits.open(destination_file_path) as fits_hdu_list:
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, numpy.moveaxis(expected_pixel_array, -1, 0))


def test_16_bit_partial_apng(tmp_path):
    source_file_path = tmp_path / "partial.png"
    write_partial_apng(source_file_path)
    destination_file_path = tmp_path / "partial.fits"
    media_probe_result, _ = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=16)
    assert media_probe_result.estimated_decoded_bytes == 16
    expected_pixel_array = numpy.array([[[0, 0, 0, 0], [1, 257, 65535, 65535]]], dtype=numpy.uint16)
    numpy.testing.assert_array_equal(fits.getdata(destination_file_path), numpy.moveaxis(expected_pixel_array, -1, 0))


@pytest.mark.parametrize("uses_borrowed_stream", [False, True])
def test_png_decoder_failure_releases_mapping_and_preserves_caller_stream(tmp_path, monkeypatch, uses_borrowed_stream):
    """Propagate the codec error after releasing the map without closing a borrowed file."""
    source_file_path = tmp_path / "source.png"
    write_sixteen_bit_png(source_file_path, 2, numpy.zeros((2, 3, 3), dtype=numpy.uint16))
    media_probe_facts = probe_media_input(source_file_path, "image").media_probe_facts
    observed_png_mappings = []

    def raise_png_decode_error(png_file_mapping):
        """Fail inside the codec after receiving the read-only mapping.

        Args:
            png_file_mapping: Encoded PNG bytes borrowed by the decoder.
        """
        assert not png_file_mapping.closed
        observed_png_mappings.append(png_file_mapping)
        raise ValueError("PNG decode failed")

    monkeypatch.setattr(imagecodecs, "png_decode", raise_png_decode_error)
    with source_file_path.open("rb") as source_file_stream:
        with pytest.raises(ValueError, match="PNG decode failed"):
            convert_to_fits(
                source_file_stream if uses_borrowed_stream else source_file_path,
                media_probe_facts=media_probe_facts,
                max_decoded_bytes=36,
            )
        assert len(observed_png_mappings) == 1 and observed_png_mappings[0].closed
        assert not source_file_stream.closed
        source_file_stream.seek(0)
        assert source_file_stream.read() == source_file_path.read_bytes()


def test_multiframe_png_maps_input_and_releases_it(tmp_path, monkeypatch):
    source_file_path = tmp_path / "many.png"
    animation_frame_array = numpy.random.default_rng(17).integers(0, 65536, (32, 16, 16, 3), dtype=numpy.uint16)
    source_file_path.write_bytes(imagecodecs.apng_encode(animation_frame_array))
    assert source_file_path.stat().st_size > 10 * animation_frame_array[0].nbytes
    decode_animation_frame = imagecodecs.apng_decode
    mapped_file_buffers = []

    def decode_mapped_animation_frame(apng_file_mapping, **animation_frame_options):
        """Assert the decoder receives a read-only mmap and delegate to imagecodecs.

        Args:
            apng_file_mapping: Read-only mmap containing encoded APNG bytes.
            animation_frame_options: Keyword arguments forwarded to imagecodecs.
        """
        assert isinstance(apng_file_mapping, mmap.mmap) and memoryview(apng_file_mapping).readonly
        mapped_file_buffers.append(apng_file_mapping)
        return decode_animation_frame(apng_file_mapping, **animation_frame_options)

    monkeypatch.setattr(imagecodecs, "apng_decode", decode_mapped_animation_frame)
    destination_file_path = tmp_path / "first.fits"
    convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=animation_frame_array[0].nbytes)
    assert mapped_file_buffers[0].closed
    numpy.testing.assert_array_equal(fits.getdata(destination_file_path), numpy.moveaxis(animation_frame_array[0], -1, 0))


def test_16_bit_apng_imports_first_frame(tmp_path):
    source_file_path = tmp_path / "animated.png"
    destination_file_path = tmp_path / "animated.fits"
    animation_frame_array = numpy.array(
        [
            [[[0x1234, 0x2345, 0x3456], [0x1235, 0x2346, 0x3457]]],
            [[[0x1236, 0x2347, 0x3458], [0x1237, 0x2348, 0x3459]]],
        ],
        dtype=numpy.uint16,
    )
    source_file_path.write_bytes(imagecodecs.apng_encode(animation_frame_array, delay=100))

    media_probe_result, media_conversion_result = convert_test_media(source_file_path, destination_file_path, max_decoded_bytes=4096)

    assert media_probe_result.import_media_action == "to_fits" and media_probe_result.is_media_supported
    assert media_probe_result.probe_warning_codes == ("first_frame_only",)
    assert (
        media_conversion_result.media_probe_facts.image_channel_count == 3
        and media_conversion_result.media_probe_facts.sample_bit_depth == 16
    )
    with fits.open(destination_file_path) as fits_hdu_list:
        numpy.testing.assert_array_equal(fits_hdu_list[0].data, numpy.moveaxis(animation_frame_array[0], -1, 0))


@pytest.mark.parametrize("pillow_image_mode", ["1", "I;16"])
def test_special_png_transparency_is_not_silently_removed(tmp_path, pillow_image_mode):
    media_file_path = tmp_path / "transparent.png"
    Image.new(pillow_image_mode, (2, 2)).save(media_file_path, transparency=0)
    assert "pixel_mode_not_supported" in probe_media_input(media_file_path, "image").probe_blocker_codes


def test_grayscale_tiff_with_two_extra_samples_is_not_rgb(tmp_path):
    media_file_path = tmp_path / "extras.tiff"
    tifffile.imwrite(
        media_file_path,
        numpy.zeros((4, 5, 3), dtype=numpy.uint16),
        photometric="minisblack",
        planarconfig="contig",
        extrasamples=["unspecified", "unspecified"],
    )
    assert "pixel_mode_not_supported" in probe_media_input(media_file_path, "image").probe_blocker_codes
