import struct
import warnings

import numpy as np
import pytest
import tifffile
from astropy.io import fits
from PIL import Image, ImageCms

from astrophoto_new.services.media.decoding import (
    MediaDecodeError,
    capabilities,
    convert_to_fits,
    inspect_fits,
    probe,
    probe_video,
)


def make_ser(path, *, width=2, height=2, frames=1, bit_depth=8, color_id=0, payload=None):
    header = bytearray(178)
    header[:14] = b"LUCAM-RECORDER"
    struct.pack_into("<6I", header, 18, color_id, 1, width, height, bit_depth, frames)
    plane_count = 3 if color_id in (100, 101) else 1
    bytes_per_sample = 1 if bit_depth <= 8 else 2
    frame_size = width * height * plane_count * bytes_per_sample
    path.write_bytes(bytes(header) + (payload if payload is not None else bytes(frame_size * frames)))


def make_avi(path):
    lists = b"LIST" + struct.pack("<I", 4) + b"hdrl" + b"LIST" + struct.pack("<I", 4) + b"movi"
    path.write_bytes(b"RIFF" + struct.pack("<I", len(lists) + 4) + b"AVI " + lists)


def bmff_box(kind: bytes, payload: bytes = b""):
    return struct.pack(">I", len(payload) + 8) + kind + payload


def test_capabilities_match_decoder_support_boundaries():
    items = {(item.source_format, item.media_type): item for item in capabilities()}

    assert items[("fits", "image")].import_status == "supported"
    assert items[("jpeg", "image")].import_status == "conditional"
    assert items[("nef", "image")].import_status == "unsupported"
    assert items[("heic", "image")].import_status == "unsupported"
    assert items[("ser", "video")].import_status == "conditional"
    assert items[("avi", "video")].import_status == "unsupported"
    assert items[("mp4", "video")].import_status == "unsupported"
    assert items[("mov", "video")].import_status == "unsupported"


def test_fits_probe_reads_primary_structure_without_changing_source(tmp_path):
    source = tmp_path / "frame.fit"
    pixels = np.arange(20, dtype=np.uint16).reshape(4, 5)
    header = fits.Header({"BAYERPAT": "RGGB", "BZERO": 32768, "BSCALE": 1})
    fits.PrimaryHDU(pixels, header=header).writeto(source)
    original = source.read_bytes()

    result = probe(source, "image", max_probe_units=10)

    assert result.action == "copy"
    assert result.source_format == result.internal_format == "fits"
    assert result.facts is not None
    assert (result.facts.width, result.facts.height, result.facts.channels) == (5, 4, 1)
    assert result.facts.pixel_representation == "cfa" and result.facts.cfa_pattern == "RGGB"
    assert result.facts.sample_type == "uint16" and result.facts.bit_depth == 16
    assert source.read_bytes() == original


def test_truncated_fits_payload_is_blocked(tmp_path):
    source = tmp_path / "truncated.fit"
    fits.PrimaryHDU(np.ones((8, 8), dtype=np.uint16)).writeto(source)
    source.write_bytes(source.read_bytes()[:-1])

    result = probe(source, "image", max_probe_units=10)

    assert result.action == "blocked"
    assert result.blockers


def test_unmarked_fits_cube_is_not_assumed_to_be_rgb(tmp_path):
    source = tmp_path / "cube.fit"
    fits.PrimaryHDU(np.ones((3, 4, 5), dtype=np.uint16)).writeto(source)

    facts = inspect_fits(source)

    assert (facts.width, facts.height) == (5, 4)
    assert facts.channels is None
    assert facts.pixel_representation == "unknown"


@pytest.mark.parametrize("mode", ["L", "RGB", "RGBA"])
def test_png_conversion_preserves_decoded_array_and_alpha(tmp_path, mode):
    source = tmp_path / "sample.png"
    destination = tmp_path / "sample.fits"
    if mode == "L":
        pixels = np.arange(12, dtype=np.uint8).reshape(3, 4)
    else:
        channels = 3 if mode == "RGB" else 4
        pixels = np.arange(3 * 4 * channels, dtype=np.uint8).reshape(3, 4, channels)
    Image.fromarray(pixels, mode=mode).save(source)

    checked = probe(source, "image", max_probe_units=10)
    converted = convert_to_fits(source, destination, max_decoded_bytes=4096)

    assert checked.action == "to_fits" and checked.supported
    assert checked.estimated_decoded_bytes == pixels.nbytes
    assert checked.estimated_output_bytes == pixels.nbytes + 2880
    assert converted.facts.file_format == "fits"
    assert converted.facts.pixel_representation == ("other" if mode == "RGBA" else "mono" if mode == "L" else "rgb")
    assert converted.facts.channels == (4 if mode == "RGBA" else 1 if mode == "L" else 3)
    with fits.open(destination) as hdus:
        actual = hdus[0].data
        if mode in {"RGB", "RGBA"}:
            actual = np.moveaxis(actual, 0, -1)
        assert np.array_equal(actual, pixels)


def test_16_bit_png_is_not_reduced_to_8_bit(tmp_path):
    source = tmp_path / "sixteen.png"
    destination = tmp_path / "sixteen.fits"
    pixels = np.arange(12, dtype=np.uint16).reshape(3, 4) * 3000
    Image.fromarray(pixels).save(source)

    result = convert_to_fits(source, destination, max_decoded_bytes=4096)

    assert result.facts.bit_depth == 16
    with fits.open(destination) as hdus:
        assert np.array_equal(hdus[0].data, pixels)


def test_icc_profile_is_preserved_as_a_fits_extension(tmp_path):
    source = tmp_path / "profiled.png"
    destination = tmp_path / "profiled.fits"
    image = Image.fromarray(np.arange(12, dtype=np.uint8).reshape(2, 2, 3), mode="RGB")
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    image.save(source, icc_profile=profile)

    result = convert_to_fits(source, destination, max_decoded_bytes=4096)

    assert result.facts.media_properties["icc_profile_preserved"] is True
    with fits.open(destination) as hdus:
        stored = bytes(hdus["AP_ICC_PROFILE"].data["PROFILE"][0])
        assert stored == profile


def test_tiff_multipage_is_blocked_instead_of_importing_first_page(tmp_path):
    source = tmp_path / "stack.tif"
    tifffile.imwrite(source, np.ones((3, 4), dtype=np.uint16), append=True)
    tifffile.imwrite(source, np.full((3, 4), 2, dtype=np.uint16), append=True)

    result = probe(source, "image", max_probe_units=10)

    assert result.action == "blocked"
    assert result.blockers == ("multiple_tiff_images",)


def test_tiff_conversion_preserves_16_bit_channel_order(tmp_path):
    source = tmp_path / "rgb16.tif"
    destination = tmp_path / "rgb16.fits"
    pixels = np.arange(3 * 4 * 3, dtype=np.uint16).reshape(3, 4, 3) * 100
    tifffile.imwrite(source, pixels, photometric="rgb")

    result = convert_to_fits(source, destination, max_decoded_bytes=4096)

    assert result.facts.bit_depth == 16
    assert result.facts.pixel_representation == "rgb"
    with fits.open(destination) as hdus:
        actual = np.moveaxis(hdus[0].data, 0, -1)
        assert np.array_equal(actual, pixels)


def test_probe_does_not_change_process_warning_filters(tmp_path):
    source = tmp_path / "small.png"
    Image.fromarray(np.zeros((2, 2), dtype=np.uint8), mode="L").save(source)
    before = tuple(warnings.filters)

    result = probe(source, "image", max_probe_units=10)

    assert result.action == "to_fits"
    assert tuple(warnings.filters) == before


def test_ser_is_registered_copy_only_without_claiming_frame_decode(tmp_path):
    ser = tmp_path / "capture.ser"
    make_ser(ser)

    result = probe_video(ser, max_probe_units=10)
    assert result.action == "copy" and result.source_format == "ser"
    assert "codec_not_decoded" in result.warnings
    assert result.facts is not None and result.facts.media_properties["decode_status"] == "not_decoded"


def test_ser_truncation_and_frame_count_budget_are_blocked(tmp_path):
    broken_ser = tmp_path / "broken.ser"
    make_ser(broken_ser, payload=b"\x00")
    result = probe_video(broken_ser, max_probe_units=10)
    assert result.action == "blocked" and result.blockers == ("invalid_ser_payload_size",)

    multi_frame_ser = tmp_path / "two-frames.ser"
    make_ser(multi_frame_ser, frames=2)
    limited = probe_video(multi_frame_ser, max_probe_units=1)
    assert limited.action == "blocked" and limited.blockers == ("frame_count_limit_exceeded",)
    assert probe_video(multi_frame_ser, max_probe_units=2).action == "copy"


def test_ser_twelve_bit_samples_use_two_byte_storage(tmp_path):
    source = tmp_path / "twelve-bit.ser"
    make_ser(source, bit_depth=12)

    result = probe_video(source, max_probe_units=10)

    assert result.action == "copy"
    assert result.facts is not None
    assert result.facts.bit_depth == 12
    assert result.facts.media_properties["frame_count"] == 1


def test_avi_mp4_and_mov_are_not_accepted_from_container_signature_alone(tmp_path):
    avi = tmp_path / "capture.avi"
    mp4 = tmp_path / "capture.mp4"
    mov = tmp_path / "capture.mov"
    make_avi(avi)
    mp4.write_bytes(bmff_box(b"ftyp", b"isom\x00\x00\x00\x00isom") + bmff_box(b"moov"))
    mov.write_bytes(bmff_box(b"ftyp", b"qt  \x00\x00\x00\x00qt  ") + bmff_box(b"moov"))

    for source in (avi, mp4, mov):
        result = probe_video(source, max_probe_units=10)
        assert result.action == "blocked"
        assert result.blockers == ("video_track_and_codec_not_verified",)


def test_video_signature_does_not_make_it_an_image(tmp_path):
    source = tmp_path / "capture.ser"
    make_ser(source)

    result = probe(source, "image", max_probe_units=10)

    assert result.action == "blocked" and result.blockers == ("wrong_media_type",)


def test_raw_and_heif_report_missing_decoder_without_fallback(tmp_path):
    raw = tmp_path / "capture.nef"
    heif = tmp_path / "capture.heic"
    raw.write_bytes(b"not decoded")
    heif.write_bytes(b"ftypheic not decoded")

    assert probe(raw, "image", max_probe_units=10).blockers == ("raw_decoder_not_installed",)
    assert probe(heif, "image", max_probe_units=10).blockers == ("heif_decoder_not_installed",)


def test_decode_budget_is_checked_before_conversion(tmp_path):
    source = tmp_path / "sample.png"
    destination = tmp_path / "sample.fits"
    Image.fromarray(np.zeros((20, 20), dtype=np.uint8), mode="L").save(source)

    with pytest.raises(MediaDecodeError, match="decoded_memory_limit"):
        convert_to_fits(source, destination, max_decoded_bytes=10)
    assert not destination.exists()


@pytest.mark.parametrize("color,channels", [(2, 3), (6, 4)])
def test_high_precision_color_png_is_blocked_before_pillow_conversion(tmp_path, color, channels):
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    path = tmp_path / "precision.png"
    header = struct.pack(">IIBBBBB", 2, 1, 16, color, 0, 0, 0)
    pixels = b"\0" + b"\x12\x34" * channels + b"\x12\x35" * channels
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))
    assert probe(path, "image", max_probe_units=10).blockers == ("pixel_mode_not_supported",)


@pytest.mark.parametrize("mode", ["1", "I;16"])
def test_special_png_transparency_is_not_silently_removed(tmp_path, mode):
    path = tmp_path / "transparent.png"
    Image.new(mode, (2, 2)).save(path, transparency=0)
    assert "pixel_mode_not_supported" in probe(path, "image", max_probe_units=10).blockers


def test_grayscale_tiff_with_two_extra_samples_is_not_rgb(tmp_path):
    path = tmp_path / "extras.tiff"
    tifffile.imwrite(
        path,
        np.zeros((4, 5, 3), dtype=np.uint16),
        photometric="minisblack",
        planarconfig="contig",
        extrasamples=["unspecified", "unspecified"],
    )
    assert "pixel_mode_not_supported" in probe(path, "image", max_probe_units=10).blockers
