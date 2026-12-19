"""Validate video containers for copy-only import without decoding frames."""

from __future__ import annotations

import struct
from pathlib import Path

from ....core.paths import checked_path
from ....domain.assets import PixelRepresentation
from .formats import extension_warnings
from .models import MediaDecodeError, MediaFacts, ProbeResult, blocked


def probe_video(path: Path, *, max_probe_units: int) -> ProbeResult:
    """Validate a copy-only supported container without claiming decoding/playback."""
    source = checked_path(path)
    if not source.is_file() or source.stat().st_size < 12:
        return blocked(source.suffix.lstrip(".").lower() or "unknown", "unreadable")
    try:
        source_format = _sniff_video_format(source)
    except MediaDecodeError as exc:
        return blocked(source.suffix.lstrip(".").lower() or "unknown", exc.code)
    if source_format is None:
        return blocked(source.suffix.lstrip(".").lower() or "unknown", "unsupported_video_container")
    if source_format != "ser":
        return blocked(source_format, "video_track_and_codec_not_verified")
    if max_probe_units < 1:
        return blocked(source_format, "container_probe_budget_exceeded")
    size = source.stat().st_size
    properties: dict[str, object] = {"container": source_format, "codec": "unknown", "decode_status": "not_decoded"}
    try:
        properties.update(_inspect_ser(source, max_probe_units=max_probe_units))
    except MediaDecodeError as exc:
        return blocked(source_format, exc.code)
    facts = MediaFacts(
        source_format,
        size,
        _optional_int(properties.get("width")),
        _optional_int(properties.get("height")),
        _optional_int(properties.get("channels")),
        _video_representation(properties),
        None,
        _optional_int(properties.get("bit_depth")),
        None,
        properties,
    )
    return ProbeResult(
        "copy",
        source_format,
        source_format,
        facts.pixel_representation,
        facts.bit_depth,
        "unknown",
        properties,
        size,
        ("codec_not_decoded", *extension_warnings(source, source_format)),
        (),
        facts,
    )


def _sniff_video_format(path: Path) -> str | None:
    with path.open("rb") as stream:
        header = stream.read(32)
    if header[:14] == b"LUCAM-RECORDER":
        return "ser"
    if header[:4] == b"RIFF" and header[8:12] == b"AVI ":
        return "avi"
    if header[4:8] == b"ftyp":
        brand = header[8:12].decode("ascii", errors="ignore").strip().lower()
        if brand in {"heic", "heix", "hevc", "hevx", "mif1", "msf1", "avif", "avis"}:
            return None
        fmt = "mov" if brand == "qt" else "mp4"
        return fmt
    return None


def _inspect_ser_header(path: Path, file_size: int, *, max_probe_units: int) -> dict[str, object]:
    with path.open("rb") as stream:
        data = stream.read(178)
    if len(data) != 178 or data[:14] != b"LUCAM-RECORDER":
        raise MediaDecodeError("invalid_ser_header")
    color_id, endian, width, height, bit_depth, frame_count = struct.unpack_from("<6I", data, 18)
    if not width or not height or not frame_count or not 1 <= bit_depth <= 16:
        raise MediaDecodeError("invalid_ser_dimensions")
    if frame_count > max_probe_units:
        raise MediaDecodeError("frame_count_limit_exceeded")
    if endian not in (0, 1):
        raise MediaDecodeError("invalid_ser_endianness")
    color = {
        0: (1, "mono", None),
        8: (1, "cfa", "RGGB"),
        9: (1, "cfa", "GRBG"),
        10: (1, "cfa", "GBRG"),
        11: (1, "cfa", "BGGR"),
        16: (1, "cfa", "CYYM"),
        17: (1, "cfa", "YCMY"),
        18: (1, "cfa", "YMCY"),
        19: (1, "cfa", "MYYC"),
        100: (3, "rgb", None),
        101: (3, "rgb", None),
    }.get(color_id)
    if color is None:
        raise MediaDecodeError("unknown_ser_color_id")
    channels, representation, cfa = color
    bytes_per_sample = 1 if bit_depth <= 8 else 2
    frame_bytes = width * height * channels * bytes_per_sample
    expected = 178 + frame_bytes * frame_count
    has_timestamps = file_size == expected + frame_count * 8
    if file_size < expected or (file_size > expected and not has_timestamps):
        raise MediaDecodeError("invalid_ser_payload_size")
    return {
        "container": "ser",
        "color_id": color_id,
        "little_endian_flag": endian,
        "width": width,
        "height": height,
        "channels": channels,
        "bit_depth": bit_depth,
        "frame_count": frame_count,
        "has_timestamps": has_timestamps,
        "cfa_pattern": cfa,
        "pixel_representation": representation,
    }


def _inspect_ser(path: Path, *, max_probe_units: int) -> dict[str, object]:
    return _inspect_ser_header(path, path.stat().st_size, max_probe_units=max_probe_units)


def _video_representation(properties: dict[str, object]) -> PixelRepresentation:
    value = properties.get("pixel_representation")
    if value in {"mono", "cfa", "rgb", "other", "unknown"}:
        return value
    return "unknown"


def _optional_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None
