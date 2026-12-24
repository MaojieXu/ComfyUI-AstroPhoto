"""Report decoder capabilities and dispatch input probes by content."""

from __future__ import annotations

import stat
import struct
from pathlib import Path

import tifffile
from astropy.io.fits.verify import VerifyError
from PIL import Image, UnidentifiedImageError

from ....core.filesystem.paths import resolve_checked_path
from ....domain.assets import AssetMediaType
from .fits import estimated_fits_size, inspect_fits
from .formats import HEIF_FORMATS, RAW_EXTENSIONS, RAW_FORMATS, STATIC_FORMATS, extension_warnings, sniff_format
from .models import DecoderCapability, MediaDecodeError, ProbeResult, blocked
from .raster import probe_raster, probe_raw, raster_linearity
from .video import probe_video


def capabilities() -> list[DecoderCapability]:
    """Return real decoder/copy capability, independent of file extensions alone."""
    rows = [DecoderCapability("fits", kind, True, "supported", "fits", ("mono", "other", "unknown"), ()) for kind in ("image", "sequence")]
    for source_format in sorted(STATIC_FORMATS):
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
        DecoderCapability(ext[1:], kind, True, "conditional", "fits", ("mono",), ("camera_and_encoding_dependent",))
        for ext in sorted(RAW_EXTENSIONS)
        for kind in ("image", "sequence")
    )
    rows.extend(
        DecoderCapability(source_format, kind, False, "unsupported", "fits", (), ("heif_decoder_not_installed",))
        for source_format in ("heic", "heif", "avif")
        for kind in ("image", "sequence")
    )
    rows.extend(
        DecoderCapability(fmt, "video", True, "conditional", "ser", ("mono", "rgb"), ("checked_per_file_for_frame_layout",))
        for fmt in ("ser", "avi", "mov", "mp4")
    )
    return rows


def probe(path: Path, expected_media_type: AssetMediaType, *, original_name: str | None = None) -> ProbeResult:
    """Inspect actual content and report whether the input can be safely admitted."""
    source = resolve_checked_path(path)
    name = Path(original_name or source.name)
    source_format = "unknown"
    try:
        metadata = source.stat()
        if not stat.S_ISREG(metadata.st_mode):
            return blocked("unknown", "unreadable")
        size = metadata.st_size
        with source.open("rb") as stream:
            header = stream.read(26)
        if not header:
            return blocked("unknown", "empty_file")
        source_format = sniff_format(header, name.suffix.lower())
        if source_format in HEIF_FORMATS:
            return blocked(source_format, "heif_decoder_not_installed")
        warnings = extension_warnings(name, source_format)
        if source_format in STATIC_FORMATS or source_format in RAW_FORMATS or source_format == "fits":
            if expected_media_type not in ("image", "sequence"):
                return blocked(source_format, "wrong_media_type")
            copy = False
            if source_format == "fits":
                facts, copy = inspect_fits(source, size)
            elif source_format in RAW_FORMATS:
                facts = probe_raw(source, source_format, size)
            else:
                facts, raster_warnings = probe_raster(source, source_format, header, size)
                warnings += raster_warnings
            source_bit_depth = facts.media_properties.get("source_bit_depth", facts.bit_depth)
            if not isinstance(source_bit_depth, int) or isinstance(source_bit_depth, bool):
                source_bit_depth = facts.bit_depth
            return ProbeResult(
                "to_fits",
                source_format,
                "fits",
                facts.pixel_representation,
                source_bit_depth,
                raster_linearity(source_format),
                facts.media_properties,
                estimated_fits_size(facts),
                warnings,
                (),
                facts,
                can_copy_fits=copy,
            )

        if source_format == "unknown":
            return blocked(source_format, "unsupported_format")
        if expected_media_type != "video":
            return blocked(source_format, "wrong_media_type")
        return probe_video(source, source_format, size, warnings)
    except MediaDecodeError as exc:
        return blocked(source_format, exc.code)
    except (
        OSError,
        ValueError,
        TypeError,
        OverflowError,
        IndexError,
        KeyError,
        struct.error,
        VerifyError,
        tifffile.TiffFileError,
        UnidentifiedImageError,
        Image.DecompressionBombError,
    ):
        return blocked(source_format, "unreadable")
