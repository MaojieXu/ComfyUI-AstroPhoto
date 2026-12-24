"""Bounded media probing and conversion for imports.

This package only describes or converts bytes. It does not publish files, register
assets, retain source paths, or change process-wide decoder settings.
"""

from .fits import convert_to_fits
from .models import (
    MediaConversionResult,
    MediaDecodeError,
    MediaDecoderCapabilityRecord,
    MediaImportActionType,
    MediaImportStatusType,
    MediaProbeFactsRecord,
    MediaProbeResult,
)
from .probing import list_decoder_capabilities, probe_media_input

__all__ = [
    "MediaDecodeError",
    "MediaConversionResult",
    "MediaDecoderCapabilityRecord",
    "MediaImportActionType",
    "MediaImportStatusType",
    "MediaProbeFactsRecord",
    "MediaProbeResult",
    "convert_to_fits",
    "list_decoder_capabilities",
    "probe_media_input",
]
