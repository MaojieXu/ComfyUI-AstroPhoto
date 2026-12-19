"""Bounded media probing and conversion for imports.

This package only describes or converts bytes. It does not publish files, register
assets, retain source paths, or change process-wide decoder settings.
"""

from .fits import convert_to_fits, inspect_fits
from .models import (
    ConversionResult,
    DecoderCapability,
    ImportStatus,
    MediaAction,
    MediaDecodeError,
    MediaFacts,
    ProbeResult,
)
from .probing import capabilities, probe
from .video import probe_video

__all__ = [
    "ConversionResult",
    "DecoderCapability",
    "ImportStatus",
    "MediaAction",
    "MediaDecodeError",
    "MediaFacts",
    "ProbeResult",
    "capabilities",
    "convert_to_fits",
    "inspect_fits",
    "probe",
    "probe_video",
]
