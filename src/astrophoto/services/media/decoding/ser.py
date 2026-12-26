"""SER v3 frame storage. The caller owns both streams and publication."""

import struct
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from typing import BinaryIO

import numpy

from .formats import SER_MAGIC_SIGNATURE
from .models import MediaDecodeError

SER_HEADER_FORMAT = struct.Struct("<14s7I120sQQ")
_SER_MONO_COLOR_ID = 0
_SER_RGB_COLOR_ID = 100
_SER_BGR_COLOR_ID = 101
_SER_MOSAIC_COLOR_IDS = (8, 9, 10, 11, 16, 17, 18, 19)
_SER_MAX_FRAME_COUNT = 0xFFFFFFFF
_SER_TIMESTAMP_BYTES = 8
_TIMESTAMPS_PER_CHUNK = 8192


@dataclass(frozen=True, slots=True)
class SerFrameLayout:
    """Describe a SER layout. A zero frame count allows decoding until EOF."""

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
        """Return the complete byte count for the declared layout."""
        return self.calculate_stream_size_bytes(self.ser_frame_count, self.has_timestamp_trailer)

    def calculate_stream_size_bytes(self, ser_frame_count: int, has_timestamp_trailer: bool) -> int:
        """Size the header, pixels and timestamps for an estimated or final count.

        Args:
            ser_frame_count: Declared or actually written frames.
            has_timestamp_trailer: Whether every frame has a stored timestamp.
        """
        timestamp_stride_bytes = _SER_TIMESTAMP_BYTES if has_timestamp_trailer else 0
        return SER_HEADER_FORMAT.size + ser_frame_count * (self.frame_stride_bytes + timestamp_stride_bytes)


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
    if len(header_payload_bytes) != SER_HEADER_FORMAT.size or not header_payload_bytes.startswith(SER_MAGIC_SIGNATURE):
        raise MediaDecodeError("invalid_ser_header")
    (
        _,
        _,
        color_model_identifier,
        byte_order_code,
        image_width_pixels,
        image_height_pixels,
        sample_bit_depth,
        ser_frame_count,
        *_,
    ) = SER_HEADER_FORMAT.unpack(header_payload_bytes)
    if not image_width_pixels or not image_height_pixels or not ser_frame_count or not 1 <= sample_bit_depth <= 16:
        raise MediaDecodeError("invalid_ser_dimensions")
    if byte_order_code not in (0, 1):
        raise MediaDecodeError("invalid_ser_endianness")
    if color_model_identifier in (_SER_RGB_COLOR_ID, _SER_BGR_COLOR_ID):
        image_channel_count = 3
    elif color_model_identifier == _SER_MONO_COLOR_ID or color_model_identifier in _SER_MOSAIC_COLOR_IDS:
        image_channel_count = 1
    else:
        raise MediaDecodeError("unknown_ser_color_id")
    source_frame_layout = SerFrameLayout(
        image_width_pixels,
        image_height_pixels,
        image_channel_count,
        sample_bit_depth,
        ser_frame_count,
        has_bgr_order=color_model_identifier == _SER_BGR_COLOR_ID,
        is_big_endian=byte_order_code == 1,
    )
    if file_size_bytes == source_frame_layout.output_size_bytes:
        return source_frame_layout
    if file_size_bytes != source_frame_layout.calculate_stream_size_bytes(ser_frame_count, has_timestamp_trailer=True):
        raise MediaDecodeError("invalid_ser_payload_size")
    return replace(source_frame_layout, has_timestamp_trailer=True)


def stream_ser_frame_views(
    source_stream_handle: BinaryIO,
    ser_frame_layout: SerFrameLayout,
) -> Iterator[memoryview]:
    """Yield standardized byte views valid until the next frame is read.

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
            interleaved_pixel_view = source_pixel_array.reshape(-1, 3)
            interleaved_pixel_view[:, [0, 2]] = interleaved_pixel_view[:, [2, 0]]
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
        chunk_timestamp_count = min(_TIMESTAMPS_PER_CHUNK, ser_frame_count)
        expected_chunk_bytes = _SER_TIMESTAMP_BYTES * chunk_timestamp_count
        timestamp_chunk_bytes = source_stream_handle.read(expected_chunk_bytes)
        if len(timestamp_chunk_bytes) != expected_chunk_bytes:
            raise MediaDecodeError("invalid_ser_payload_size")
        yield timestamp_chunk_bytes
        ser_frame_count -= chunk_timestamp_count


def write_ser_stream(
    output_stream_handle: BinaryIO,
    ser_frame_layout: SerFrameLayout,
    frame_byte_views: Iterable[memoryview],
    operation_control_callback: Callable[[], None],
    timestamp_trailer_stream: BinaryIO | None = None,
) -> tuple[int, bool]:
    """Stream standardized pixels and valid timestamps into one SER output.

    Args:
        output_stream_handle: Writable SER stream owned by the caller.
        ser_frame_layout: Target frame layout and expected frame count.
        frame_byte_views: Standardized pixel bytes in display order.
        operation_control_callback: Cancellation or stop callback invoked between frames.
        timestamp_trailer_stream: Optional source timestamp stream to copy.

    Returns:
        The written frame count and whether a timestamp trailer was preserved.
    """
    output_stream_handle.write(bytes(SER_HEADER_FORMAT.size))
    frame_stride_bytes = ser_frame_layout.frame_stride_bytes
    written_frame_count = 0
    for frame_byte_view in frame_byte_views:
        operation_control_callback()
        if frame_byte_view.nbytes != frame_stride_bytes:
            raise MediaDecodeError("video_frame_changed")
        output_stream_handle.write(frame_byte_view)
        written_frame_count += 1
    if (
        not written_frame_count
        or written_frame_count > _SER_MAX_FRAME_COUNT
        or ser_frame_layout.ser_frame_count
        and written_frame_count != ser_frame_layout.ser_frame_count
    ):
        raise MediaDecodeError("invalid_video_frame_count")
    first_timestamp_ticks = 0
    if timestamp_trailer_stream is not None:
        # Validate before appending. Never round native 100 ns ticks through datetime.
        trailer_offset_bytes = timestamp_trailer_stream.tell()
        last_timestamp_ticks = 0
        for timestamp_chunk_bytes in _stream_ser_timestamps(
            timestamp_trailer_stream,
            written_frame_count,
            operation_control_callback,
        ):
            timestamp_tick_array = numpy.frombuffer(timestamp_chunk_bytes, dtype="<u8")
            chunk_start_ticks = int(timestamp_tick_array[0])
            if (
                not chunk_start_ticks
                or chunk_start_ticks < last_timestamp_ticks
                or numpy.any(timestamp_tick_array[1:] < timestamp_tick_array[:-1])
            ):
                first_timestamp_ticks = 0
                break
            first_timestamp_ticks = first_timestamp_ticks or chunk_start_ticks
            last_timestamp_ticks = int(timestamp_tick_array[-1])
        if first_timestamp_ticks:
            timestamp_trailer_stream.seek(trailer_offset_bytes)
            for timestamp_chunk_bytes in _stream_ser_timestamps(
                timestamp_trailer_stream,
                written_frame_count,
                operation_control_callback,
            ):
                output_stream_handle.write(timestamp_chunk_bytes)
    operation_control_callback()
    output_end_bytes = output_stream_handle.tell()
    has_timestamp_trailer = bool(first_timestamp_ticks)
    expected_size_bytes = ser_frame_layout.calculate_stream_size_bytes(written_frame_count, has_timestamp_trailer)
    if output_end_bytes != expected_size_bytes:
        raise MediaDecodeError("invalid_ser_payload_size")
    output_stream_handle.seek(0)
    output_stream_handle.write(
        SER_HEADER_FORMAT.pack(
            SER_MAGIC_SIGNATURE,
            0,
            _SER_MONO_COLOR_ID if ser_frame_layout.frame_channel_count == 1 else _SER_RGB_COLOR_ID,
            0,
            ser_frame_layout.frame_width_pixels,
            ser_frame_layout.frame_height_pixels,
            ser_frame_layout.sample_bit_depth,
            written_frame_count,
            b"",
            0,
            first_timestamp_ticks,
        )
    )
    output_stream_handle.seek(output_end_bytes)
    return written_frame_count, has_timestamp_trailer
