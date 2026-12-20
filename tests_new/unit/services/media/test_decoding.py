import mmap
import struct
import warnings

import imagecodecs
import numpy as np
import pytest
import tifffile
from astropy.io import fits
from astropy.utils.exceptions import AstropyUserWarning
from PIL import Image, ImageCms
from tests_new.support.image_samples import write_palette_alpha_tiff, write_partial_apng, write_png16

from astrophoto_new.services.media.decoding import (
    MediaDecodeError,
    capabilities,
    convert_to_fits,
    probe,
)
from astrophoto_new.services.media.decoding.formats import RAW_EXTENSIONS


def convert(source, destination, *, max_decoded_bytes):
    facts = probe(source, "image").facts
    result, payload = convert_to_fits(source, facts=facts, max_decoded_bytes=max_decoded_bytes)
    destination.write_bytes(payload)
    return result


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
    assert items[("nef", "image")].import_status == "conditional"
    assert items[("heic", "image")].import_status == "unsupported"
    assert items[("ser", "video")].import_status == "conditional"
    for fmt in ("avi", "mp4", "mov"):
        assert items[(fmt, "video")].import_status == "conditional"
        assert items[(fmt, "video")].internal_format == "ser"


def test_fits_probe_reads_primary_structure_without_changing_source(tmp_path):
    source = tmp_path / "frame.fit"
    pixels = np.arange(20, dtype=np.uint16).reshape(4, 5)
    header = fits.Header({"BAYERPAT": "RGGB", "BZERO": 32768, "BSCALE": 1})
    fits.PrimaryHDU(pixels, header=header).writeto(source)
    original = source.read_bytes()

    result = probe(source, "image")

    assert result.action == "to_fits"
    assert result.source_format == result.internal_format == "fits"
    assert result.facts is not None
    assert (result.facts.width, result.facts.height, result.facts.channels) == (5, 4, 1)
    assert result.facts.pixel_representation == "mono"
    assert result.facts.sample_type == "uint16" and result.facts.bit_depth == 16
    assert source.read_bytes() == original


@pytest.mark.parametrize(
    "dtype,bscale,bzero,blank",
    [("int16", 0.5, 100.0, True), ("float32", 2.0, -10.0, False)],
)
def test_fits_nonstandard_scaling_and_blank_preserve_raw_samples(tmp_path, dtype, bscale, bzero, blank):
    source = tmp_path / "scaled.fit"
    destination = tmp_path / "scaled.fits"
    pixels = np.array([-32768, -2, 0, 1, 42, 32767], dtype=dtype).reshape(2, 3)
    hdu = fits.PrimaryHDU(pixels)
    hdu.header["BSCALE"] = bscale
    hdu.header["BZERO"] = bzero
    if blank:
        hdu.header["BLANK"] = 0
    hdu.writeto(source)

    checked = probe(source, "image")
    converted = convert(source, destination, max_decoded_bytes=4096)

    assert checked.action == "to_fits" and checked.supported
    assert checked.source_bit_depth == pixels.dtype.itemsize * 8
    assert checked.facts is not None and checked.facts.sample_type == dtype
    assert converted.facts.bit_depth == pixels.dtype.itemsize * 8
    assert converted.facts.sample_type == dtype
    with fits.open(destination) as hdus:
        assert np.array_equal(hdus[0].data, pixels)
        assert not {"BSCALE", "BZERO", "BLANK"} & set(hdus[0].header)


def test_fits_standard_unsigned_with_blank_preserves_unsigned_samples(tmp_path):
    source = tmp_path / "unsigned.fit"
    destination = tmp_path / "unsigned.fits"
    pixels = np.array([[0, 1, 32768, 65535]], dtype=np.uint16)
    hdu = fits.PrimaryHDU(pixels)
    hdu.header["BLANK"] = 0
    hdu.writeto(source)

    checked = probe(source, "image")
    convert(source, destination, max_decoded_bytes=4096)

    assert checked.action == "to_fits" and checked.supported
    assert checked.facts is not None and checked.facts.sample_type == "uint16"
    with fits.open(destination) as hdus:
        assert np.array_equal(hdus[0].data, pixels)
        assert "BLANK" not in hdus[0].header


def test_truncated_fits_payload_is_blocked(tmp_path):
    source = tmp_path / "truncated.fit"
    fits.PrimaryHDU(np.ones((8, 8), dtype=np.uint16)).writeto(source)
    source.write_bytes(source.read_bytes()[:-1])

    with pytest.warns(AstropyUserWarning, match="truncated"):
        result = probe(source, "image")

    assert result.action == "blocked"
    assert result.blockers == ("invalid_fits_payload",)


def test_unmarked_fits_cube_is_not_assumed_to_be_rgb(tmp_path):
    source = tmp_path / "cube.fit"
    fits.PrimaryHDU(np.ones((3, 4, 5), dtype=np.uint16)).writeto(source)

    facts = probe(source, "image").facts

    assert (facts.width, facts.height) == (5, 4)
    assert facts.channels == 3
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

    checked = probe(source, "image")
    converted = convert(source, destination, max_decoded_bytes=4096)

    assert checked.action == "to_fits" and checked.supported
    assert checked.estimated_decoded_bytes == pixels.nbytes
    assert checked.estimated_output_bytes == 5760
    assert converted.facts.file_format == "fits"
    assert converted.facts.pixel_representation == ("mono" if mode == "L" else "unknown")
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

    result = convert(source, destination, max_decoded_bytes=4096)

    assert result.facts.bit_depth == 16
    with fits.open(destination) as hdus:
        assert np.array_equal(hdus[0].data, pixels)


def test_icc_profile_is_not_copied(tmp_path):
    source = tmp_path / "profiled.png"
    destination = tmp_path / "profiled.fits"
    image = Image.fromarray(np.arange(12, dtype=np.uint8).reshape(2, 2, 3), mode="RGB")
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    image.save(source, icc_profile=profile)

    result = convert(source, destination, max_decoded_bytes=4096)

    assert "icc_profile" not in str(result)
    with fits.open(destination) as hdus:
        assert len(hdus) == 1 and "APPIX" not in hdus[0].header


def test_tiff_multipage_imports_first_page_only(tmp_path):
    source = tmp_path / "stack.tif"
    tifffile.imwrite(source, np.ones((3, 4), dtype=np.uint16), append=True)
    tifffile.imwrite(source, np.full((3, 4), 2, dtype=np.uint16), append=True)

    result = probe(source, "image")

    assert result.warnings == ("first_page_only",)
    destination = tmp_path / "stack.fits"
    convert(source, destination, max_decoded_bytes=24)
    np.testing.assert_array_equal(fits.getdata(destination), np.ones((3, 4), dtype=np.uint16))


@pytest.mark.parametrize("suffix", ["png", "webp"])
def test_animation_imports_first_frame_and_warns(tmp_path, suffix):
    source = tmp_path / f"animation.{suffix}"
    first = Image.new("RGB", (5, 4), (30, 80, 120))
    first.save(source, save_all=True, append_images=[Image.new("RGB", first.size)], lossless=True, duration=100)
    result = probe(source, "image")
    assert result.warnings == ("first_frame_only",)
    destination = tmp_path / "frame.fits"
    convert(source, destination, max_decoded_bytes=60)
    np.testing.assert_array_equal(fits.getdata(destination), np.moveaxis(np.asarray(first), -1, 0))


def test_apng_default_image_is_not_an_animation_frame(tmp_path):
    source = tmp_path / "poster.png"
    first = Image.new("RGB", (5, 4), (30, 80, 120))
    cover = Image.new("RGB", first.size)
    cover.save(source, save_all=True, default_image=True, append_images=[first, cover], duration=100)
    destination = tmp_path / "frame.fits"
    convert(source, destination, max_decoded_bytes=60)
    np.testing.assert_array_equal(fits.getdata(destination), np.moveaxis(np.asarray(first), -1, 0))


def test_pillow_warning_is_not_promoted_but_error_blocks(tmp_path, monkeypatch):
    source = tmp_path / "sample.png"
    Image.new("L", (4, 4)).save(source)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)
    with pytest.warns(Image.DecompressionBombWarning):
        convert(source, tmp_path / "frame.fits", max_decoded_bytes=16)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 5)
    assert probe(source, "image").blockers == ("unreadable",)


def test_original_filename_is_used_for_image_and_video_warnings(tmp_path):
    source = tmp_path / "upload"
    Image.new("L", (4, 4)).save(source, format="PNG")
    assert not probe(source, "image", original_name="image.png").warnings
    make_ser(source)
    assert not probe(source, "video", original_name="video.ser").warnings
    assert probe(source, "video", original_name="video.mp4").warnings == ("extension_content_mismatch",)


def test_tiff_conversion_preserves_16_bit_channel_order(tmp_path):
    source = tmp_path / "rgb16.tif"
    destination = tmp_path / "rgb16.fits"
    pixels = np.arange(3 * 4 * 3, dtype=np.uint16).reshape(3, 4, 3) * 100
    tifffile.imwrite(source, pixels, photometric="rgb")

    result = convert(source, destination, max_decoded_bytes=4096)

    assert result.facts.bit_depth == 16
    assert result.facts.pixel_representation == "unknown"
    with fits.open(destination) as hdus:
        actual = np.moveaxis(hdus[0].data, 0, -1)
        assert np.array_equal(actual, pixels)


def test_tiff_float16_widens_losslessly_to_float32(tmp_path):
    source = tmp_path / "float16.tif"
    destination = tmp_path / "float16.fits"
    pixels = np.array(
        [0.0, -0.0, np.finfo(np.float16).smallest_subnormal, 1.5, 65504.0, np.inf, -np.inf, np.nan],
        dtype=np.float16,
    ).reshape(2, 4)
    tifffile.imwrite(source, pixels, photometric="minisblack")

    checked = probe(source, "image")
    converted = convert(source, destination, max_decoded_bytes=4096)

    assert checked.action == "to_fits" and checked.supported
    assert checked.source_bit_depth == 16
    assert checked.facts is not None and checked.facts.sample_type == "float32"
    assert checked.estimated_decoded_bytes == pixels.astype(np.float32).nbytes
    assert converted.facts.bit_depth == 32 and converted.facts.sample_type == "float32"
    with fits.open(destination) as hdus:
        actual = hdus[0].data
        assert actual.dtype.name == "float32"
        np.testing.assert_array_equal(actual, pixels.astype(np.float32))


def test_tiff_palette_expands_to_lossless_uint16_rgb(tmp_path):
    source = tmp_path / "palette.tif"
    destination = tmp_path / "palette.fits"
    indices = np.array([[0, 1], [2, 3]], dtype=np.uint8)
    colormap = np.zeros((3, 256), dtype=np.uint16)
    colormap[:, 0] = [0x1234, 0x2345, 0x3456]
    colormap[:, 1] = [0x1235, 0x2346, 0x3457]
    colormap[:, 2] = [0x1236, 0x2347, 0x3458]
    colormap[:, 3] = [0x1237, 0x2348, 0x3459]
    tifffile.imwrite(source, indices, photometric="palette", colormap=colormap)

    checked = probe(source, "image")
    converted = convert(source, destination, max_decoded_bytes=4096)

    assert checked.action == "to_fits" and checked.supported
    assert checked.source_bit_depth == 8
    assert checked.facts is not None
    assert (checked.facts.channels, checked.facts.bit_depth, checked.facts.sample_type) == (3, 16, "uint16")
    assert converted.facts.channels == 3 and converted.facts.bit_depth == 16
    with fits.open(destination) as hdus:
        np.testing.assert_array_equal(hdus[0].data, colormap[:, indices])


@pytest.mark.parametrize("dtype,entries", [("<u4", 256), ("<u2", 257)])
def test_palette_rejects_wrong_type_or_size(tmp_path, dtype, entries):
    source = tmp_path / "invalid.tif"
    colors = np.zeros((3, entries), dtype=dtype)
    if colors.itemsize == 4:
        colors[0, 0] = 65536
    write_palette_alpha_tiff(source, colors)
    assert probe(source, "image").blockers == ("pixel_mode_not_supported",)


def test_tiff_palette_with_alpha_expands_to_uint16_rgba(tmp_path):
    source = tmp_path / "palette-alpha.tif"
    destination = tmp_path / "palette-alpha.fits"
    colormap = np.zeros((3, 256), dtype="<u2")
    colormap[:, 0] = [0x1234, 0x2345, 0x3456]
    colormap[:, 1] = [0x1235, 0x2346, 0x3457]
    colormap[:, 2] = [0x1236, 0x2347, 0x3458]
    colormap[:, 3] = [0x1237, 0x2348, 0x3459]
    indices, alpha = write_palette_alpha_tiff(source, colormap)
    checked = probe(source, "image")
    converted = convert(source, destination, max_decoded_bytes=4096)

    assert checked.action == "to_fits" and checked.supported
    assert checked.source_bit_depth == 8
    assert checked.facts is not None
    assert (checked.facts.channels, checked.facts.bit_depth, checked.facts.sample_type) == (4, 16, "uint16")
    assert converted.facts.channels == 4
    expected = np.concatenate((colormap[:, indices], alpha.astype(np.uint16)[None, ...]), axis=0)
    with fits.open(destination) as hdus:
        np.testing.assert_array_equal(hdus[0].data, expected)


def test_multichannel_raw_rejected_before_copy(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    import rawpy
    from tests_new.support.image_samples import write_dng

    source = tmp_path / "multi.dng"
    write_dng(source)
    facts = probe(source, "image").facts
    visible = SimpleNamespace(ndim=3, copy=lambda: pytest.fail("Unexpected multi-channel copy"))
    monkeypatch.setattr(rawpy, "imread", lambda _: nullcontext(SimpleNamespace(raw_image_visible=visible)))
    with pytest.raises(MediaDecodeError, match="raw_layout_unsupported"):
        convert_to_fits(source, facts=facts, max_decoded_bytes=1024**2)


def test_expanded_raw_extensions_route_to_libraw(tmp_path):
    items = {item.source_format for item in capabilities() if item.media_type == "image"}
    assert {suffix[1:] for suffix in RAW_EXTENSIONS} <= items
    for suffix in (".3fr", ".ari", ".erf", ".kdc", ".mrw", ".x3f"):
        source = tmp_path / f"capture{suffix}"
        source.write_bytes(b"not a decodable raw")
        result = probe(source, "image")
        assert result.source_format == suffix[1:]
        assert result.action == "blocked" and result.blockers == ("raw_not_supported",)


def test_probe_does_not_change_process_warning_filters(tmp_path):
    source = tmp_path / "small.png"
    Image.fromarray(np.zeros((2, 2), dtype=np.uint8), mode="L").save(source)
    before = tuple(warnings.filters)

    result = probe(source, "image")

    assert result.action == "to_fits"
    assert tuple(warnings.filters) == before


def test_ser_is_planned_for_standardization(tmp_path):
    ser = tmp_path / "capture.ser"
    make_ser(ser)

    result = probe(ser, "video")
    assert result.action == "to_ser" and result.source_format == "ser"
    assert result.estimated_output_bytes == ser.stat().st_size


def test_ser_header_probe_does_not_scan_every_frame(tmp_path):
    broken_ser = tmp_path / "broken.ser"
    make_ser(broken_ser, payload=b"\x00")
    result = probe(broken_ser, "video")
    assert result.action == "blocked" and result.blockers == ("invalid_ser_payload_size",)

    multi_frame_ser = tmp_path / "two-frames.ser"
    make_ser(multi_frame_ser, frames=10001)
    limited = probe(multi_frame_ser, "video")
    assert limited.action == "to_ser"


def test_ser_twelve_bit_samples_use_two_byte_storage(tmp_path):
    source = tmp_path / "twelve-bit.ser"
    make_ser(source, bit_depth=12)

    result = probe(source, "video")

    assert result.action == "to_ser"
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
        result = probe(source, "video")
        assert result.action == "blocked"
        assert result.blockers == ("video_track_and_codec_not_verified",)


def test_video_signature_does_not_make_it_an_image(tmp_path):
    source = tmp_path / "capture.ser"
    make_ser(source)

    result = probe(source, "image")

    assert result.action == "blocked" and result.blockers == ("wrong_media_type",)


def test_invalid_raw_and_unsupported_heif_are_blocked(tmp_path):
    raw = tmp_path / "capture.nef"
    heif = tmp_path / "capture.heic"
    raw.write_bytes(b"not decoded")
    heif.write_bytes(b"ftypheic not decoded")

    assert probe(raw, "image").blockers == ("raw_not_supported",)
    assert probe(heif, "image").blockers == ("heif_decoder_not_installed",)


def test_decode_budget_is_checked_before_conversion(tmp_path):
    source = tmp_path / "sample.png"
    destination = tmp_path / "sample.fits"
    Image.fromarray(np.zeros((20, 20), dtype=np.uint8), mode="L").save(source)

    with pytest.raises(MediaDecodeError, match="decoded_memory_limit"):
        convert(source, destination, max_decoded_bytes=10)
    assert not destination.exists()


@pytest.mark.parametrize("color,channels", [(2, 3), (4, 2), (6, 4)])
def test_high_precision_color_png_preserves_channels_and_low_bits(tmp_path, color, channels):
    path = tmp_path / "precision.png"
    values = np.array([[0x1234, 0x2345, 0x3456, 0x4567], [0x1235, 0x2346, 0x3457, 0x4568]], dtype=np.uint16)[:, :channels].reshape(
        1, 2, channels
    )
    write_png16(path, color, values)

    checked = probe(path, "image")
    destination = tmp_path / "precision.fits"
    converted = convert(path, destination, max_decoded_bytes=4096)

    assert checked.action == "to_fits" and checked.supported
    assert checked.facts is not None
    assert (checked.facts.channels, checked.facts.bit_depth, checked.facts.sample_type) == (channels, 16, "uint16")
    assert converted.facts.channels == channels and converted.facts.bit_depth == 16
    with fits.open(destination) as hdus:
        np.testing.assert_array_equal(hdus[0].data, np.moveaxis(values, -1, 0))


def test_16_bit_rgb_png_transparency_expands_to_rgba(tmp_path):
    source = tmp_path / "transparent.png"
    destination = tmp_path / "transparent.fits"
    values = np.array([0x1234, 0x1234, 0x1234, 0x1235, 0x1234, 0x1234], dtype=np.uint16).reshape(1, 2, 3)
    write_png16(source, 2, values, struct.pack(">HHH", 0x1234, 0x1234, 0x1234))

    checked = probe(source, "image")
    convert(source, destination, max_decoded_bytes=4096)

    assert checked.action == "to_fits" and checked.facts is not None and checked.facts.channels == 4
    expected = np.array(
        [
            [[0x1234, 0x1234, 0x1234, 0], [0x1235, 0x1234, 0x1234, 65535]],
        ],
        dtype=np.uint16,
    )
    with fits.open(destination) as hdus:
        np.testing.assert_array_equal(hdus[0].data, np.moveaxis(expected, -1, 0))


def test_16_bit_partial_apng(tmp_path):
    source = tmp_path / "partial.png"
    write_partial_apng(source)
    destination = tmp_path / "partial.fits"
    checked = probe(source, "image")
    assert checked.estimated_decoded_bytes == 16
    convert(source, destination, max_decoded_bytes=16)
    expected = np.array([[[0, 0, 0, 0], [1, 257, 65535, 65535]]], dtype=np.uint16)
    np.testing.assert_array_equal(fits.getdata(destination), np.moveaxis(expected, -1, 0))


def test_multiframe_png_maps_input_and_releases_it(tmp_path, monkeypatch):
    source = tmp_path / "many.png"
    frames = np.random.default_rng(17).integers(0, 65536, (32, 16, 16, 3), dtype=np.uint16)
    source.write_bytes(imagecodecs.apng_encode(frames))
    assert source.stat().st_size > 10 * frames[0].nbytes
    decode = imagecodecs.apng_decode
    buffers = []

    def observe(data, *, index):
        assert isinstance(data, mmap.mmap) and memoryview(data).readonly
        buffers.append(data)
        return decode(data, index=index)

    monkeypatch.setattr(imagecodecs, "apng_decode", observe)
    destination = tmp_path / "first.fits"
    convert(source, destination, max_decoded_bytes=frames[0].nbytes)
    assert buffers[0].closed
    np.testing.assert_array_equal(fits.getdata(destination), np.moveaxis(frames[0], -1, 0))


def test_16_bit_apng_imports_first_frame(tmp_path):
    source = tmp_path / "animated.png"
    destination = tmp_path / "animated.fits"
    frames = np.array(
        [
            [[[0x1234, 0x2345, 0x3456], [0x1235, 0x2346, 0x3457]]],
            [[[0x1236, 0x2347, 0x3458], [0x1237, 0x2348, 0x3459]]],
        ],
        dtype=np.uint16,
    )
    source.write_bytes(imagecodecs.apng_encode(frames, delay=100))

    checked = probe(source, "image")
    converted = convert(source, destination, max_decoded_bytes=4096)

    assert checked.action == "to_fits" and checked.supported
    assert checked.warnings == ("first_frame_only",)
    assert converted.facts.channels == 3 and converted.facts.bit_depth == 16
    with fits.open(destination) as hdus:
        np.testing.assert_array_equal(hdus[0].data, np.moveaxis(frames[0], -1, 0))


@pytest.mark.parametrize("mode", ["1", "I;16"])
def test_special_png_transparency_is_not_silently_removed(tmp_path, mode):
    path = tmp_path / "transparent.png"
    Image.new(mode, (2, 2)).save(path, transparency=0)
    assert "pixel_mode_not_supported" in probe(path, "image").blockers


def test_grayscale_tiff_with_two_extra_samples_is_not_rgb(tmp_path):
    path = tmp_path / "extras.tiff"
    tifffile.imwrite(
        path,
        np.zeros((4, 5, 3), dtype=np.uint16),
        photometric="minisblack",
        planarconfig="contig",
        extrasamples=["unspecified", "unspecified"],
    )
    assert "pixel_mode_not_supported" in probe(path, "image").blockers
