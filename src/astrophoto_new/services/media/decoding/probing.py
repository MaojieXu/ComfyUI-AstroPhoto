"""Report decoder capabilities and dispatch input probes by content."""

from __future__ import annotations

import struct
from pathlib import Path

import tifffile
from astropy.io.fits.verify import VerifyError
from PIL import Image, UnidentifiedImageError

from ....core.paths import checked_path
from ....domain.assets import AssetMediaType
from .fits import estimated_fits_size, inspect_fits
from .formats import HEIF_FORMATS, RAW_EXTENSIONS, RAW_FORMATS, STATIC_FORMATS, extension_warnings, sniff_format
from .models import DecoderCapability, MediaDecodeError, ProbeResult, blocked
from .raster import probe_raster, raster_linearity
from .video import probe_video


def capabilities() -> list[DecoderCapability]:
    """Return real decoder/copy capability, independent of file extensions alone."""
    rows = [
        DecoderCapability("fits", kind, True, "supported", "fits", ("mono", "cfa", "rgb", "other", "unknown"), ())
        for kind in ("image", "sequence")
    ]
    for source_format in ("jpeg", "png", "tiff"):
        rows.extend(
            DecoderCapability(
                source_format,
                kind,
                True,
                "conditional",
                "fits",
                ("mono", "rgb", "other"),
                ("checked_per_file_for_frames_channels_alpha_and_precision",),
            )
            for kind in ("image", "sequence")
        )
    rows.extend(
        DecoderCapability(ext[1:], kind, False, "unsupported", "fits", (), ("raw_decoder_not_installed",))
        for ext in sorted(RAW_EXTENSIONS)
        for kind in ("image", "sequence")
    )
    rows.extend(
        DecoderCapability(source_format, kind, False, "unsupported", "fits", (), ("heif_decoder_not_installed",))
        for source_format in ("heic", "heif", "avif")
        for kind in ("image", "sequence")
    )
    rows.append(
        DecoderCapability(
            "ser",
            "video",
            True,
            "conditional",
            "ser",
            ("mono", "cfa", "rgb", "other"),
            ("original_copy_only", "frame_count_bounded", "pixel_payload_not_decoded"),
        )
    )
    rows.extend(
        DecoderCapability(ext[1:], "video", False, "unsupported", None, (), ("video_track_and_codec_not_verified",))
        for ext in (".avi", ".mov", ".mp4")
    )
    return rows


def probe(path: Path, expected_media_type: AssetMediaType, *, max_probe_units: int) -> ProbeResult:
    """Inspect actual content and report whether the input can be safely admitted."""
    source = checked_path(path)
    if not source.is_file():
        return blocked("unknown", "unreadable")
    size = source.stat().st_size
    if size <= 0:
        return blocked("unknown", "empty_file")

    try:
        source_format = sniff_format(source)
        if source_format == "fits":
            facts = inspect_fits(source)
            if expected_media_type not in ("image", "sequence"):
                return blocked(source_format, "wrong_media_type")
            return ProbeResult(
                "copy",
                source_format,
                "fits",
                facts.pixel_representation,
                facts.bit_depth,
                "unknown",
                facts.media_properties,
                size,
                extension_warnings(source, source_format),
                (),
                facts,
            )

        if source_format in RAW_FORMATS:
            return blocked(source_format, "raw_decoder_not_installed")
        if source_format in HEIF_FORMATS:
            return blocked(source_format, "heif_decoder_not_installed")

        if source_format in STATIC_FORMATS:
            if expected_media_type not in ("image", "sequence"):
                return blocked(source_format, "wrong_media_type")
            facts = probe_raster(source, source_format)
            return ProbeResult(
                "to_fits",
                source_format,
                "fits",
                facts.pixel_representation,
                facts.bit_depth,
                raster_linearity(source_format),
                facts.media_properties,
                estimated_fits_size(facts),
                extension_warnings(source, source_format),
                (),
                facts,
            )

        video = probe_video(source, max_probe_units=max_probe_units)
        if video.action != "blocked":
            if expected_media_type != "video":
                return blocked(video.source_format, "wrong_media_type")
            return video
        return video
    except MediaDecodeError as exc:
        return blocked(sniff_format(source), exc.code)
    except (
        OSError,
        ValueError,
        TypeError,
        OverflowError,
        struct.error,
        VerifyError,
        tifffile.TiffFileError,
        UnidentifiedImageError,
        Image.DecompressionBombError,
    ):
        return blocked(source.suffix.lstrip(".").lower() or "unknown", "unreadable")
