"""SER v3 frame storage. The caller owns both streams and publication."""

import struct
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import BinaryIO

import numpy

from .models import MediaDecodeError

SER_HEADER_FORMAT = struct.Struct("<14s7I120sQQ")
SER_MAGIC_SIGNATURE = b"LUCAM-RECORDER"


@dataclass(frozen=True, slots=True)
class SerFrameLayout:
    """Describe one SER stream's frame shape, count and byte order."""

    frame_width_pixels: int
    frame_height_pixels: int
    frame_channel_count: int
    sample_bit_depth: int
    ser_frame_count: int
    has_timestamp_trailer: bool = False
    has_bgr_order: bool = False
    is_big_endian: bool = False

    @property
    def frame_stride_bytes(self) -> int:
        """Return the stored byte width of one video frame."""
        return self.frame_width_pixels * self.frame_height_pixels * self.frame_channel_count * (1 if self.sample_bit_depth <= 8 else 2)

    @property
    def output_size_bytes(self) -> int:
        """Return the complete SER byte count including header and timestamps."""
        return SER_HEADER_FORMAT.size + self.ser_frame_count * (self.frame_stride_bytes + 8 * int(self.has_timestamp_trailer))


def read_ser_header_layout(
    input_stream_handle: BinaryIO,
    file_size_bytes: int,
) -> SerFrameLayout:
    """Validate one SER header and return its bounded stream layout.

    Args:
        input_stream_handle: Open binary SER stream positioned at the header.
        file_size_bytes: Exact source file size in bytes.

    Returns:
        Validated SER frame layout.
    """
    header_payload_bytes = input_stream_handle.read(SER_HEADER_FORMAT.size)
    if len(header_payload_bytes) != SER_HEADER_FORMAT.size or header_payload_bytes[:14] != SER_MAGIC_SIGNATURE:
        raise MediaDecodeError("invalid_ser_header")
    (
        _,
        _,
        color_model_identifier,
        byte_endian_mode,
        image_width_pixels,
        image_height_pixels,
        sample_bit_depth,
        ser_frame_count,
        *_,
    ) = SER_HEADER_FORMAT.unpack(header_payload_bytes)
    if not image_width_pixels or not image_height_pixels or not ser_frame_count or not 1 <= sample_bit_depth <= 16:
        raise MediaDecodeError("invalid_ser_dimensions")
    if byte_endian_mode not in (0, 1):
        raise MediaDecodeError("invalid_ser_endianness")
    if color_model_identifier not in (0, 8, 9, 10, 11, 16, 17, 18, 19, 100, 101):
        raise MediaDecodeError("unknown_ser_color_id")
    image_channel_count = 3 if color_model_identifier in (100, 101) else 1
    frame_payload_end_offset = (
        SER_HEADER_FORMAT.size
        + image_width_pixels * image_height_pixels * image_channel_count * (1 if sample_bit_depth <= 8 else 2) * ser_frame_count
    )
    if file_size_bytes not in (
        frame_payload_end_offset,
        frame_payload_end_offset + 8 * ser_frame_count,
    ):
        raise MediaDecodeError("invalid_ser_payload_size")
    return SerFrameLayout(
        image_width_pixels,
        image_height_pixels,
        image_channel_count,
        sample_bit_depth,
        ser_frame_count,
        file_size_bytes > frame_payload_end_offset,
        color_model_identifier == 101,
        byte_endian_mode == 1,
    )


def stream_ser_frame_views(
    source_stream_handle: BinaryIO,
    ser_frame_layout: SerFrameLayout,
) -> Iterator[memoryview]:
    """Yield standardized frame views while reading one SER source stream.

    Args:
        source_stream_handle: Open SER stream positioned after its header.
        ser_frame_layout: Validated source frame layout.
    """
    frame_byte_buffer = bytearray(ser_frame_layout.frame_stride_bytes)
    source_pixel_array = numpy.frombuffer(
        frame_byte_buffer,
        dtype="u1" if ser_frame_layout.sample_bit_depth <= 8 else "<u2",
    )
    for _ in range(ser_frame_layout.ser_frame_count):
        if source_stream_handle.readinto(frame_byte_buffer) != len(frame_byte_buffer):
            raise MediaDecodeError("invalid_ser_payload_size")
        if ser_frame_layout.is_big_endian and ser_frame_layout.sample_bit_depth > 8:
            source_pixel_array.byteswap(inplace=True)
        if ser_frame_layout.has_bgr_order:
            rgb_pixel_view = source_pixel_array.reshape(-1, 3)
            rgb_pixel_view[:, [0, 2]] = rgb_pixel_view[:, [2, 0]]
        yield memoryview(frame_byte_buffer)


def _stream_ser_timestamps(
    source_stream_handle: BinaryIO,
    ser_frame_count: int,
    operation_control_callback: Callable[[], None],
) -> Iterator[bytes]:
    """Yield timestamp bytes in bounded chunks while observing cancellation.

    Args:
        source_stream_handle: Open SER stream positioned at timestamp bytes.
        ser_frame_count: Remaining frame timestamps to consume.
        operation_control_callback: Cancellation and stop callback.
    """
    while ser_frame_count:
        operation_control_callback()
        timestamp_chunk_count = min(8192, ser_frame_count)
        timestamp_chunk_bytes = source_stream_handle.read(8 * timestamp_chunk_count)
        if len(timestamp_chunk_bytes) != 8 * timestamp_chunk_count:
            raise MediaDecodeError("invalid_ser_payload_size")
        yield timestamp_chunk_bytes
        ser_frame_count -= timestamp_chunk_count


def write_ser_stream(
    output_stream_handle: BinaryIO,
    ser_frame_layout: SerFrameLayout,
    video_frame_arrays: Iterable[memoryview],
    operation_control_callback: Callable[[], None],
    timestamp_trailer_stream: BinaryIO | None = None,
) -> tuple[int, bool]:
    """Stream standardized pixels and valid timestamps into one SER output.

    Args:
        output_stream_handle: Writable SER stream owned by the caller.
        ser_frame_layout: Target frame layout and expected frame count.
        video_frame_arrays: Frame byte views in display order.
        operation_control_callback: Cancellation or stop callback invoked between frames.
        timestamp_trailer_stream: Optional source timestamp stream to copy.

    Returns:
        The written frame count and whether a timestamp trailer was preserved.
    """
    output_stream_handle.write(bytes(SER_HEADER_FORMAT.size))
    written_frame_count = 0
    for decoded_video_frame in video_frame_arrays:
        operation_control_callback()
        if decoded_video_frame.nbytes != ser_frame_layout.frame_stride_bytes:
            raise MediaDecodeError("video_frame_changed")
        output_stream_handle.write(decoded_video_frame)
        written_frame_count += 1
    if (
        not written_frame_count
        or written_frame_count > 0xFFFFFFFF
        or ser_frame_layout.ser_frame_count
        and written_frame_count != ser_frame_layout.ser_frame_count
    ):
        raise MediaDecodeError("invalid_video_frame_count")
    utc_tick_origin = 0
    if timestamp_trailer_stream is not None:
        # Validate before appending. Never round native 100 ns ticks through datetime.
        trailer_start_offset = timestamp_trailer_stream.tell()
        last_timestamp_ticks = 0
        for timestamp_chunk_bytes in _stream_ser_timestamps(
            timestamp_trailer_stream,
            written_frame_count,
            operation_control_callback,
        ):
            timestamp_tick_values = numpy.frombuffer(timestamp_chunk_bytes, dtype="<u8")
            if (
                not timestamp_tick_values[0]
                or int(timestamp_tick_values[0]) < last_timestamp_ticks
                or numpy.any(timestamp_tick_values[1:] < timestamp_tick_values[:-1])
            ):
                utc_tick_origin = 0
                break
            utc_tick_origin = utc_tick_origin or int(timestamp_tick_values[0])
            last_timestamp_ticks = int(timestamp_tick_values[-1])
        if utc_tick_origin:
            timestamp_trailer_stream.seek(trailer_start_offset)
            for timestamp_chunk_bytes in _stream_ser_timestamps(
                timestamp_trailer_stream,
                written_frame_count,
                operation_control_callback,
            ):
                output_stream_handle.write(timestamp_chunk_bytes)
    operation_control_callback()
    output_end_offset = output_stream_handle.tell()
    expected_end_offset = SER_HEADER_FORMAT.size + written_frame_count * (ser_frame_layout.frame_stride_bytes + 8 * bool(utc_tick_origin))
    if output_end_offset != expected_end_offset:
        raise MediaDecodeError("invalid_ser_payload_size")
    output_stream_handle.seek(0)
    output_stream_handle.write(
        SER_HEADER_FORMAT.pack(
            SER_MAGIC_SIGNATURE,
            0,
            0 if ser_frame_layout.frame_channel_count == 1 else 100,
            0,
            ser_frame_layout.frame_width_pixels,
            ser_frame_layout.frame_height_pixels,
            ser_frame_layout.sample_bit_depth,
            written_frame_count,
            b"",
            0,
            utc_tick_origin,
        )
    )
    output_stream_handle.seek(output_end_offset)
    return written_frame_count, bool(utc_tick_origin)
