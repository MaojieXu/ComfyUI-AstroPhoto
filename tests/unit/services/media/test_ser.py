"""Verify SER round trips, timestamps and video track conversion."""

import io
import struct
from pathlib import Path

import av
import numpy
import pytest

from astrophoto.services.media.decoding import probe_media_input
from astrophoto.services.media.decoding.models import MediaDecodeError
from astrophoto.services.media.decoding.ser import SerFrameLayout, write_ser_stream
from astrophoto.services.media.decoding.video import convert_to_ser

SER_HEADER_STRUCTURE = struct.Struct("<14s7I120sQQ")


def convert_test_video(media_file_path: Path) -> bytes:
    """Convert one test video or SER path and return its standardized bytes.

    Args:
        media_file_path: Test video or SER file to convert into memory.
    """
    media_probe_result = probe_media_input(media_file_path, "video")
    assert media_probe_result.is_media_supported, media_probe_result.probe_blocker_codes
    output_stream_handle = io.BytesIO()
    with media_file_path.open("rb") as source_stream_handle:
        ser_conversion_result = convert_to_ser(
            source_stream_handle,
            output_stream_handle,
            file_size_bytes=media_file_path.stat().st_size,
            media_probe_result=media_probe_result,
            operation_control_callback=lambda: None,
        )
    ser_output_bytes = output_stream_handle.getvalue()
    assert ser_conversion_result.media_probe_facts.media_file_size_bytes == len(ser_output_bytes)
    return ser_output_bytes


@pytest.mark.parametrize(
    "sample_bit_depth,color_model_identifier,byte_order_code",
    [(8, 0, 0), (10, 8, 0), (12, 0, 1), (14, 11, 1), (16, 0, 0), (8, 100, 0), (16, 100, 0), (16, 101, 1)],
)
def test_ser_roundtrip_preserves_layout_and_timestamps(tmp_path, sample_bit_depth, color_model_identifier, byte_order_code):
    media_file_path = tmp_path / "input.ser"
    image_channel_count = 3 if color_model_identifier >= 100 else 1
    sample_pixel_array = numpy.arange(3 * 4 * 6 * image_channel_count, dtype="u1" if sample_bit_depth == 8 else "<u2").reshape(
        3, 4, 6, image_channel_count
    )
    sample_pixel_array[0, 0, 0, 0] = (1 << sample_bit_depth) - 1
    source_ser_pixel_array = sample_pixel_array.byteswap() if byte_order_code else sample_pixel_array
    if color_model_identifier == 101:
        source_ser_pixel_array = source_ser_pixel_array[..., ::-1]
    timestamp_trailer_bytes = struct.pack("<3Q", 638500000000000000, 638500000000345678, 638500000001234567)
    media_file_path.write_bytes(
        SER_HEADER_STRUCTURE.pack(b"LUCAM-RECORDER", 0, color_model_identifier, byte_order_code, 6, 4, sample_bit_depth, 3, b"camera", 0, 0)
        + source_ser_pixel_array.tobytes()
        + timestamp_trailer_bytes
    )
    ser_output_bytes = convert_test_video(media_file_path)
    ser_header_values = SER_HEADER_STRUCTURE.unpack_from(ser_output_bytes)
    assert ser_header_values[2:8] == (100 if image_channel_count == 3 else 0, 0, 6, 4, sample_bit_depth, 3)
    assert ser_output_bytes[SER_HEADER_STRUCTURE.size :] == sample_pixel_array.tobytes() + timestamp_trailer_bytes
    assert ser_header_values[8] == bytes(120)
    assert ser_header_values[-1] == 638500000000000000


@pytest.mark.parametrize(
    "color_model_identifier,trailer_byte_count,expected_error_code",
    [(99, 0, "unknown_ser_color_id"), (0, 7, "invalid_ser_payload_size"), (0, 9, "invalid_ser_payload_size")],
)
def test_ser_rejects_unknown_color_or_partial_trailer(tmp_path, color_model_identifier, trailer_byte_count, expected_error_code):
    source_ser_path = tmp_path / "invalid.ser"
    source_ser_path.write_bytes(
        SER_HEADER_STRUCTURE.pack(b"LUCAM-RECORDER", 0, color_model_identifier, 0, 1, 1, 8, 1, b"", 0, 0) + bytes(1 + trailer_byte_count)
    )
    assert probe_media_input(source_ser_path, "video").probe_blocker_codes == (expected_error_code,)


def test_ser_discards_decreasing_timestamps(tmp_path):
    ser_source_path = tmp_path / "mono.ser"
    ser_source_path.write_bytes(
        SER_HEADER_STRUCTURE.pack(b"LUCAM-RECORDER", 0, 0, 0, 2, 1, 8, 2, b"", 0, 0) + bytes(4) + struct.pack("<QQ", 200, 100)
    )
    assert len(convert_test_video(ser_source_path)) == SER_HEADER_STRUCTURE.size + 4


def test_ser_unknown_frame_count_is_patched_after_writing():
    output_stream_handle = io.BytesIO()
    assert write_ser_stream(
        output_stream_handle, SerFrameLayout(2, 1, 1, 8, 0), iter([memoryview(b"12"), memoryview(b"34")]), lambda: None
    ) == (2, False)
    assert SER_HEADER_STRUCTURE.unpack_from(output_stream_handle.getvalue())[7] == 2
    assert output_stream_handle.tell() == SER_HEADER_STRUCTURE.size + 4


@pytest.mark.parametrize("frame_byte_views", [[], [memoryview(b"12"), memoryview(b"34")]])
def test_ser_rejects_missing_or_unexpected_frames(frame_byte_views):
    with pytest.raises(MediaDecodeError, match="invalid_video_frame_count"):
        write_ser_stream(io.BytesIO(), SerFrameLayout(2, 1, 1, 8, 1), frame_byte_views, lambda: None)


@pytest.mark.parametrize("last_timestamp_ticks,has_valid_trailer", [(8192, True), (8191, False)])
def test_ser_checks_timestamp_order_across_chunks(tmp_path, last_timestamp_ticks, has_valid_trailer):
    # One more than a full 8192-timestamp chunk, with one byte per frame.
    ser_frame_count = 8193
    timestamp_trailer_bytes = numpy.arange(1, ser_frame_count, dtype="<u8").tobytes() + struct.pack("<Q", last_timestamp_ticks)
    source_ser_path = tmp_path / "timestamps.ser"
    source_ser_path.write_bytes(
        SER_HEADER_STRUCTURE.pack(b"LUCAM-RECORDER", 0, 0, 0, 1, 1, 8, ser_frame_count, b"", 0, 0)
        + bytes(ser_frame_count)
        + timestamp_trailer_bytes
    )
    assert probe_media_input(source_ser_path, "video").estimated_output_bytes == source_ser_path.stat().st_size
    converted_ser_bytes = convert_test_video(source_ser_path)
    assert converted_ser_bytes[SER_HEADER_STRUCTURE.size :] == bytes(ser_frame_count) + (
        timestamp_trailer_bytes if has_valid_trailer else b""
    )
    assert SER_HEADER_STRUCTURE.unpack_from(converted_ser_bytes)[-1] == int(has_valid_trailer)


@pytest.mark.parametrize(
    "media_filename_suffix,video_codec_name,video_pixel_format",
    [("avi", "ffv1", "gray16le"), ("mov", "png", "rgb24"), ("mp4", "libx264", "yuv420p"), ("avi", "ffv1", "yuv420p10le")],
)
def test_video_tracks_convert_to_standard_ser(tmp_path, media_filename_suffix, video_codec_name, video_pixel_format):
    media_file_path = tmp_path / ("test." + media_filename_suffix)
    with av.open(str(media_file_path), "w") as video_container_writer:
        video_encoder_stream = video_container_writer.add_stream(video_codec_name, rate=10)
        video_encoder_stream.width, video_encoder_stream.height, video_encoder_stream.pix_fmt = 48, 32, video_pixel_format
        for video_frame_index in range(4):
            sample_pixel_array = numpy.arange(32 * 48, dtype=numpy.uint16).reshape(32, 48) * 31 + video_frame_index
            sample_video_frame = av.VideoFrame.from_ndarray(sample_pixel_array, format="gray16le")
            video_container_writer.mux(video_encoder_stream.encode(sample_video_frame))
        video_container_writer.mux(video_encoder_stream.encode())
    converted_ser_bytes = convert_test_video(media_file_path)
    is_mono_video = video_pixel_format == "gray16le"
    sample_bit_depth = 16 if is_mono_video or "10" in video_pixel_format else 8
    assert SER_HEADER_STRUCTURE.unpack_from(converted_ser_bytes)[2:8] == (0 if is_mono_video else 100, 0, 48, 32, sample_bit_depth, 4)
    with av.open(str(media_file_path)) as media_container_reader:
        expected_pixel_bytes = b"".join(
            decoded_video_frame.to_ndarray(
                format="gray16le" if is_mono_video else "rgb48le" if sample_bit_depth == 16 else "rgb24"
            ).tobytes()
            for decoded_video_frame in media_container_reader.decode(video=0)
        )
    assert converted_ser_bytes[SER_HEADER_STRUCTURE.size :] == expected_pixel_bytes
