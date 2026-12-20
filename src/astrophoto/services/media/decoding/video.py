"""Probe video inputs and stream their decoded pixels into one SER file."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

import av
import numpy as np

from .models import ConversionResult, MediaDecodeError, MediaFacts, ProbeResult, blocked
from .ser import HEADER, Layout, iter_ser_frames, read_ser_header, write_ser


def _open(source: BinaryIO, fmt: str):
    return av.open(source, format="avi" if fmt == "avi" else "mov", options={"protocol_whitelist": "file", "enable_drefs": "0"})


def _track(container):
    tracks = [s for s in container.streams.video if not av.stream.Disposition.attached_pic & s.disposition]
    if len(tracks) != 1:
        raise MediaDecodeError("video_track_and_codec_not_verified")
    return tracks[0]


def _layout(frame: av.VideoFrame, count: int) -> Layout:
    fmt = frame.format
    parts = fmt.components
    if not parts or any(c.is_alpha for c in parts) or frame.is_corrupt:
        raise MediaDecodeError("pixel_mode_not_supported")
    bits = max(c.bits for c in parts)
    if fmt.name.startswith("gray") and bits in (8, 16):
        channels = 1
    elif fmt.name.startswith(("rgb", "bgr", "gbrp", "yuv", "nv12", "nv21", "p010", "p016")) and len(parts) == 3 and 8 <= bits <= 16:
        channels = 3
    else:
        raise MediaDecodeError("pixel_mode_not_supported")
    return Layout(frame.width, frame.height, channels, 8 if bits == 8 else 16, count)


def _facts(layout: Layout, count: int, timestamps: bool) -> MediaFacts:
    return MediaFacts(
        "ser",
        HEADER.size + count * (layout.stride + 8 * timestamps),
        layout.width,
        layout.height,
        layout.channels,
        "mono" if layout.channels == 1 else "rgb",
        layout.bits,
        "uint8" if layout.bits <= 8 else "uint16",
        {"container": "ser", "frame_count": count, "has_timestamps": timestamps},
    )


def probe_video(source: Path, fmt: str, size: int, warnings: tuple[str, ...]) -> ProbeResult:
    try:
        with source.open("rb") as stream:
            if fmt == "ser":
                layout = read_ser_header(stream, size)
            else:
                with _open(stream, fmt) as container:
                    track = _track(container)
                    first = next(container.decode(track))
                    layout = _layout(first, track.frames)
    except MediaDecodeError as exc:
        return blocked(fmt, exc.code)
    except (av.FFmpegError, StopIteration, ValueError, OSError):
        return blocked(fmt, "video_track_and_codec_not_verified")
    facts = _facts(layout, layout.count, layout.timestamps)
    return ProbeResult(
        "to_ser",
        fmt,
        "ser",
        facts.pixel_representation,
        layout.bits,
        "unknown",
        facts.media_properties,
        layout.size if layout.count else None,
        warnings,
        (),
        facts,
    )


def _frames(container, track, layout, check):
    target = ("gray" if layout.bits == 8 else "gray16le") if layout.channels == 1 else ("rgb24" if layout.bits == 8 else "rgb48le")
    for frame in container.decode(track):
        check()
        if _layout(frame, 0) != layout:
            raise MediaDecodeError("video_frame_changed")
        pixels = np.ascontiguousarray(frame.to_ndarray(format=target))
        yield memoryview(pixels).cast("B")


def convert_to_ser(
    source: BinaryIO, destination: BinaryIO, *, size: int, probe: ProbeResult, check: Callable[[], None]
) -> ConversionResult:
    check()
    if probe.source_format == "ser":
        layout = read_ser_header(source, size)
        count, timestamps = write_ser(destination, layout, iter_ser_frames(source, layout), check, source if layout.timestamps else None)
    else:
        facts = probe.facts
        layout = Layout(facts.width, facts.height, facts.channels, facts.bit_depth, 0)
        with _open(source, probe.source_format) as container:
            track = _track(container)
            count, timestamps = write_ser(destination, layout, _frames(container, track, layout, check), check)
    return ConversionResult(_facts(layout, count, timestamps), {"source_format": probe.source_format, "conversion_method": "to_ser"})
