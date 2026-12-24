"""Probe video inputs and stream their decoded pixels into one SER file."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

import av
import numpy as np

from .models import (
    MediaConversionResult,
    MediaDecodeError,
    MediaProbeFactsRecord,
    MediaProbeResult,
    create_blocked_probe,
)
from .ser import (
    SER_HEADER_FORMAT,
    SerFrameLayout,
    read_ser_header_layout,
    stream_ser_frame_views,
    write_ser_stream,
)


def _open_video_stream(media_stream_handle: BinaryIO, media_format_name: str):
    """Open one video container from an already verified binary stream."""
    return av.open(
        media_stream_handle,
        format="avi" if media_format_name == "avi" else "mov",
        options={"protocol_whitelist": "file", "enable_drefs": "0"},
    )


def _select_video_track(media_container_reader):
    """Select the sole non-cover video track or reject ambiguous input.

    Args:
        media_container_reader: Open video container to inspect.
    """
    video_track_streams = [
        decoded_video_track
        for decoded_video_track in media_container_reader.streams.video
        if not av.stream.Disposition.attached_pic & decoded_video_track.disposition
    ]
    if len(video_track_streams) != 1:
        raise MediaDecodeError("video_track_and_codec_not_verified")
    return video_track_streams[0]


def _inspect_video_layout(
    decoded_video_frame: av.VideoFrame,
    ser_frame_count: int,
) -> SerFrameLayout:
    """Validate one decoded frame and derive the standardized SER layout.

    Args:
        decoded_video_frame: Decoded video frame whose format is verified.
        ser_frame_count: Expected frame count reported by the container.

    Returns:
        Standardized frame layout for conversion and output sizing.
    """
    media_format_name = decoded_video_frame.format
    video_format_parts = media_format_name.components
    if (
        not video_format_parts
        or any(video_format_component.is_alpha for video_format_component in video_format_parts)
        or decoded_video_frame.is_corrupt
    ):
        raise MediaDecodeError("pixel_mode_not_supported")
    sample_bit_depth = max(video_format_component.bits for video_format_component in video_format_parts)
    if media_format_name.name.startswith("gray") and sample_bit_depth in (8, 16):
        image_channel_count = 1
    elif (
        media_format_name.name.startswith(("rgb", "bgr", "gbrp", "yuv", "nv12", "nv21", "p010", "p016"))
        and len(video_format_parts) == 3
        and 8 <= sample_bit_depth <= 16
    ):
        image_channel_count = 3
    else:
        raise MediaDecodeError("pixel_mode_not_supported")
    return SerFrameLayout(
        decoded_video_frame.width,
        decoded_video_frame.height,
        image_channel_count,
        8 if sample_bit_depth == 8 else 16,
        ser_frame_count,
    )


def _build_video_facts(
    ser_frame_layout: SerFrameLayout,
    ser_frame_count: int,
    has_timestamp_trailer: bool,
) -> MediaProbeFactsRecord:
    """Summarize the standardized SER stream produced from a video source."""
    return MediaProbeFactsRecord(
        "ser",
        SER_HEADER_FORMAT.size + ser_frame_count * (ser_frame_layout.frame_stride_bytes + 8 * has_timestamp_trailer),
        ser_frame_layout.frame_width_pixels,
        ser_frame_layout.frame_height_pixels,
        ser_frame_layout.frame_channel_count,
        "mono" if ser_frame_layout.frame_channel_count == 1 else "rgb",
        ser_frame_layout.sample_bit_depth,
        "uint8" if ser_frame_layout.sample_bit_depth <= 8 else "uint16",
        {
            "container": "ser",
            "frame_count": ser_frame_count,
            "has_timestamps": has_timestamp_trailer,
        },
    )


def probe_video_input(
    source_file_path: Path,
    media_format_name: str,
    file_size_bytes: int,
    probe_warning_codes: tuple[str, ...],
) -> MediaProbeResult:
    """Probe a video or SER file and verify its first decodable frame.

    Args:
        source_file_path: Source video path to inspect.
        media_format_name: Content-detected container format.
        file_size_bytes: Source file size in bytes.
        probe_warning_codes: Non-blocking source warnings collected by the caller.

    Returns:
        A supported or blocked media probe result.
    """
    try:
        with source_file_path.open("rb") as source_stream_handle:
            if media_format_name == "ser":
                ser_frame_layout = read_ser_header_layout(
                    source_stream_handle,
                    file_size_bytes,
                )
            else:
                with _open_video_stream(
                    source_stream_handle,
                    media_format_name,
                ) as media_container_reader:
                    selected_video_track = _select_video_track(media_container_reader)
                    first_preview_frame = next(media_container_reader.decode(selected_video_track))
                    ser_frame_layout = _inspect_video_layout(
                        first_preview_frame,
                        selected_video_track.frames,
                    )
    except MediaDecodeError as video_decode_failure:
        return create_blocked_probe(
            media_format_name,
            video_decode_failure.media_error_code,
        )
    except (av.FFmpegError, StopIteration, ValueError, OSError):
        return create_blocked_probe(
            media_format_name,
            "video_track_and_codec_not_verified",
        )
    media_probe_facts = _build_video_facts(
        ser_frame_layout,
        ser_frame_layout.ser_frame_count,
        ser_frame_layout.has_timestamp_trailer,
    )
    return MediaProbeResult(
        "to_ser",
        media_format_name,
        "ser",
        media_probe_facts.pixel_value_representation,
        ser_frame_layout.sample_bit_depth,
        "unknown",
        media_probe_facts.media_format_properties,
        ser_frame_layout.output_size_bytes if ser_frame_layout.ser_frame_count else None,
        probe_warning_codes,
        (),
        media_probe_facts,
    )


def _decode_video_frames(
    media_container_reader,
    selected_video_track,
    ser_frame_layout: SerFrameLayout,
    operation_control_callback: Callable[[], None],
):
    """Decode video frames into contiguous target-format byte views.

    Args:
        media_container_reader: Open decoded video container.
        selected_video_track: Sole admitted video track.
        ser_frame_layout: Required output frame layout.
        operation_control_callback: Cancellation and stop callback between frames.
    """
    pixel_export_format = (
        ("gray" if ser_frame_layout.sample_bit_depth == 8 else "gray16le")
        if ser_frame_layout.frame_channel_count == 1
        else ("rgb24" if ser_frame_layout.sample_bit_depth == 8 else "rgb48le")
    )
    for decoded_video_frame in media_container_reader.decode(selected_video_track):
        operation_control_callback()
        if _inspect_video_layout(decoded_video_frame, 0) != ser_frame_layout:
            raise MediaDecodeError("video_frame_changed")
        source_pixel_array = np.ascontiguousarray(decoded_video_frame.to_ndarray(format=pixel_export_format))
        yield memoryview(source_pixel_array).cast("B")


def convert_to_ser(
    source_stream_handle: BinaryIO,
    output_stream_handle: BinaryIO,
    *,
    file_size_bytes: int,
    media_probe_result: MediaProbeResult,
    operation_control_callback: Callable[[], None],
) -> MediaConversionResult:
    """Stream one verified video or SER input into a standardized SER output.

    Args:
        source_stream_handle: Verified source stream positioned at byte zero.
        output_stream_handle: Write-owned output stream for the SER payload.
        file_size_bytes: Exact source byte count from the admitted probe.
        media_probe_result: Media probe that admitted the conversion.
        operation_control_callback: Cancellation or stop callback invoked during work.

    Returns:
        Final SER facts and conversion metadata.
    """
    operation_control_callback()
    if media_probe_result.source_file_format == "ser":
        ser_frame_layout = read_ser_header_layout(
            source_stream_handle,
            file_size_bytes,
        )
        written_frame_count, has_timestamp_trailer = write_ser_stream(
            output_stream_handle,
            ser_frame_layout,
            stream_ser_frame_views(source_stream_handle, ser_frame_layout),
            operation_control_callback,
            (source_stream_handle if ser_frame_layout.has_timestamp_trailer else None),
        )
    else:
        media_probe_facts = media_probe_result.media_probe_facts
        ser_frame_layout = SerFrameLayout(
            media_probe_facts.image_width_pixels,
            media_probe_facts.image_height_pixels,
            media_probe_facts.image_channel_count,
            media_probe_facts.sample_bit_depth,
            0,
        )
        with _open_video_stream(
            source_stream_handle,
            media_probe_result.source_file_format,
        ) as media_container_reader:
            selected_video_track = _select_video_track(media_container_reader)
            written_frame_count, has_timestamp_trailer = write_ser_stream(
                output_stream_handle,
                ser_frame_layout,
                _decode_video_frames(
                    media_container_reader,
                    selected_video_track,
                    ser_frame_layout,
                    operation_control_callback,
                ),
                operation_control_callback,
            )
    return MediaConversionResult(
        _build_video_facts(
            ser_frame_layout,
            written_frame_count,
            has_timestamp_trailer,
        ),
        {
            "source_format": media_probe_result.source_file_format,
            "conversion_method": "to_ser",
        },
    )
