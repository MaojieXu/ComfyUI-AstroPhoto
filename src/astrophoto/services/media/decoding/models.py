"""Media facts, import decisions and conversion results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy

from ....domain.assets import AssetMediaType, PixelRepresentationKind

type MediaImportActionType = Literal["copy", "to_fits", "to_npy", "to_ser", "blocked"]
type MediaImportStatusType = Literal["supported", "conditional", "unsupported"]


@dataclass(frozen=True, slots=True)
class MediaProbeFactsRecord:
    """Describe the file and sample layout at probing or after conversion."""

    media_file_format: str
    media_file_size_bytes: int
    image_width_pixels: int | None
    image_height_pixels: int | None
    image_channel_count: int | None
    pixel_value_representation: PixelRepresentationKind
    sample_bit_depth: int | None
    sample_data_type: str | None
    media_format_properties: dict[str, object]
    has_nonstandard_scaling: bool = False

    @property
    def estimated_decoded_bytes(self) -> int | None:
        """Estimate decoded bytes for one image or frame, accounting for sample storage width."""
        if (
            self.image_width_pixels is None
            or self.image_height_pixels is None
            or self.image_channel_count is None
            or self.sample_bit_depth is None
            or self.sample_data_type is None
        ):
            return None
        try:
            sample_byte_count = numpy.dtype(self.sample_data_type).itemsize
        except TypeError:
            return None
        return (
            self.image_width_pixels
            * self.image_height_pixels
            * self.image_channel_count
            * max(sample_byte_count, (self.sample_bit_depth + 7) // 8)
        )


@dataclass(frozen=True, slots=True)
class MediaProbeResult:
    """Report whether one media input may enter the managed media flow."""

    import_media_action: MediaImportActionType
    source_file_format: str
    internal_file_format: str | None
    pixel_value_representation: PixelRepresentationKind | None
    source_sample_bit_depth: int | None
    pixel_linearity_mode: str | None
    media_format_properties: dict[str, object]
    estimated_output_bytes: int | None
    probe_warning_codes: tuple[str, ...]
    probe_blocker_codes: tuple[str, ...]
    media_probe_facts: MediaProbeFactsRecord | None
    can_copy_fits: bool = False

    @property
    def is_media_supported(self) -> bool:
        """Return whether the probe has an action and no blocking reason."""
        return self.import_media_action != "blocked" and not self.probe_blocker_codes

    @property
    def estimated_decoded_bytes(self) -> int | None:
        """Return the decoded pixel estimate from the recorded media facts."""
        return self.media_probe_facts.estimated_decoded_bytes if self.media_probe_facts else None


@dataclass(frozen=True, slots=True)
class MediaConversionResult:
    """Pair the stored file layout with its source format and conversion method."""

    media_probe_facts: MediaProbeFactsRecord
    conversion_metadata_record: dict[str, object]


@dataclass(frozen=True, slots=True)
class MediaDecoderCapabilityRecord:
    """Describe one decoder format and the operations verified for it."""

    source_file_format: str
    asset_media_type: AssetMediaType
    can_probe_media: bool
    import_support_status: MediaImportStatusType
    internal_file_format: str | None
    supported_pixel_representations: tuple[str, ...]
    media_decoder_limitations: tuple[str, ...]


class MediaDecodeError(ValueError):
    """Report malformed media or a representation rejected by the contract."""

    def __init__(self, media_error_code: str) -> None:
        """Store the stable media decode error code.

        Args:
            media_error_code: Stable code describing the rejected media condition.
        """
        super().__init__(media_error_code)
        self.media_error_code = media_error_code


def create_blocked_probe(source_file_format: str, probe_blocker_reason: str) -> MediaProbeResult:
    """Build a blocked probe for one source format and reason code."""
    return MediaProbeResult(
        "blocked",
        source_file_format,
        None,
        None,
        None,
        None,
        {},
        None,
        (),
        (probe_blocker_reason,),
        None,
    )
