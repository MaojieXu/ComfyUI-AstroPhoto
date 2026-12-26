"""Report decoder capabilities and dispatch input probes by content."""

from __future__ import annotations

import stat
import struct
from pathlib import Path

import tifffile
from astropy.io.fits.verify import VerifyError
from PIL import Image

from ....core.filesystem.paths import resolve_checked_path
from ....domain.assets import AssetMediaType
from .fits import estimate_fits_output_bytes, inspect_fits_structure
from .formats import (
    CAMERA_RAW_FORMATS,
    HEIF_MEDIA_FORMATS,
    PNG_IHDR_PROBE_BYTES,
    STATIC_RASTER_FORMATS,
    collect_extension_warnings,
    detect_media_format,
)
from .models import MediaDecodeError, MediaDecoderCapabilityRecord, MediaProbeResult, create_blocked_probe
from .raster import probe_raster_input, probe_raw_input
from .video import probe_video_input

_IMAGE_ASSET_TYPES: tuple[AssetMediaType, ...] = ("image", "sequence")


def list_decoder_capabilities() -> list[MediaDecoderCapabilityRecord]:
    """List supported, conditional and unavailable imports in presentation order."""
    decoder_capability_records = [
        MediaDecoderCapabilityRecord(
            "fits",
            asset_media_type,
            True,
            "supported",
            "fits",
            ("mono", "other", "unknown"),
            (),
        )
        for asset_media_type in _IMAGE_ASSET_TYPES
    ]
    for source_file_format in sorted(STATIC_RASTER_FORMATS):
        decoder_capability_records.extend(
            MediaDecoderCapabilityRecord(
                source_file_format,
                asset_media_type,
                True,
                "conditional",
                "fits",
                ("mono", "rgb", "other"),
                ("checked_per_file_for_frames_channels_alpha_and_precision",),
            )
            for asset_media_type in _IMAGE_ASSET_TYPES
        )
    decoder_capability_records.extend(
        MediaDecoderCapabilityRecord(
            camera_raw_format,
            asset_media_type,
            True,
            "conditional",
            "fits",
            ("mono",),
            ("camera_and_encoding_dependent",),
        )
        for camera_raw_format in sorted(CAMERA_RAW_FORMATS)
        for asset_media_type in _IMAGE_ASSET_TYPES
    )
    decoder_capability_records.extend(
        MediaDecoderCapabilityRecord(
            source_file_format,
            asset_media_type,
            False,
            "unsupported",
            "fits",
            (),
            ("heif_decoder_not_installed",),
        )
        for source_file_format in HEIF_MEDIA_FORMATS
        for asset_media_type in _IMAGE_ASSET_TYPES
    )
    decoder_capability_records.extend(
        MediaDecoderCapabilityRecord(
            video_source_format,
            "video",
            True,
            "conditional",
            "ser",
            ("mono", "rgb"),
            ("checked_per_file_for_frame_layout",),
        )
        for video_source_format in ("ser", "avi", "mov", "mp4")
    )
    return decoder_capability_records


def probe_media_input(
    media_file_path: Path,
    expected_media_type: AssetMediaType,
    *,
    original_file_name: str | None = None,
) -> MediaProbeResult:
    """Inspect actual content and report whether the input can be safely admitted.

    Args:
        media_file_path: Source file path to inspect without modifying.
        expected_media_type: Asset media type requested by the import.
        original_file_name: Optional browser filename used for extension warnings.

    Returns:
        Supported or blocked media probe result.
    """
    source_file_path = resolve_checked_path(media_file_path)
    original_filename_path = Path(original_file_name or source_file_path.name)
    source_file_format = "unknown"
    try:
        source_file_stat = source_file_path.stat()
        if not stat.S_ISREG(source_file_stat.st_mode):
            return create_blocked_probe("unknown", "unreadable")
        file_size_bytes = source_file_stat.st_size
        with source_file_path.open("rb") as source_stream_handle:
            file_header_bytes = source_stream_handle.read(PNG_IHDR_PROBE_BYTES)
        if not file_header_bytes:
            return create_blocked_probe("unknown", "empty_file")
        source_file_format = detect_media_format(
            file_header_bytes,
            original_filename_path.suffix.lower(),
        )
        if source_file_format in HEIF_MEDIA_FORMATS:
            return create_blocked_probe(source_file_format, "heif_decoder_not_installed")
        probe_warning_codes = collect_extension_warnings(
            original_filename_path,
            source_file_format,
        )
        if source_file_format in STATIC_RASTER_FORMATS or source_file_format in CAMERA_RAW_FORMATS or source_file_format == "fits":
            if expected_media_type not in _IMAGE_ASSET_TYPES:
                return create_blocked_probe(source_file_format, "wrong_media_type")
            can_copy_primary_fits = False
            if source_file_format == "fits":
                media_probe_facts, can_copy_primary_fits = inspect_fits_structure(
                    source_file_path,
                    file_size_bytes,
                )
            elif source_file_format in CAMERA_RAW_FORMATS:
                media_probe_facts = probe_raw_input(
                    source_file_path,
                    source_file_format,
                    file_size_bytes,
                )
            else:
                media_probe_facts, raster_warning_codes = probe_raster_input(
                    source_file_path,
                    source_file_format,
                    file_header_bytes,
                    file_size_bytes,
                )
                probe_warning_codes += raster_warning_codes
            source_sample_bit_depth = media_probe_facts.media_format_properties.get(
                "source_bit_depth",
                media_probe_facts.sample_bit_depth,
            )
            if not isinstance(source_sample_bit_depth, int) or isinstance(
                source_sample_bit_depth,
                bool,
            ):
                source_sample_bit_depth = media_probe_facts.sample_bit_depth
            return MediaProbeResult(
                "to_fits",
                source_file_format,
                "fits",
                media_probe_facts.pixel_value_representation,
                source_sample_bit_depth,
                "unknown",
                media_probe_facts.media_format_properties,
                estimate_fits_output_bytes(media_probe_facts.estimated_decoded_bytes),
                probe_warning_codes,
                (),
                media_probe_facts,
                can_copy_fits=can_copy_primary_fits,
            )

        if source_file_format == "unknown":
            return create_blocked_probe(source_file_format, "unsupported_format")
        if expected_media_type != "video":
            return create_blocked_probe(source_file_format, "wrong_media_type")
        return probe_video_input(
            source_file_path,
            source_file_format,
            file_size_bytes,
            probe_warning_codes,
        )
    except MediaDecodeError as media_decode_failure:
        return create_blocked_probe(
            source_file_format,
            media_decode_failure.media_error_code,
        )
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
        Image.DecompressionBombError,
    ):
        return create_blocked_probe(source_file_format, "unreadable")
