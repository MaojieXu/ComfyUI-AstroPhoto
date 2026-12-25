"""Software configuration requests and public projection models."""

from typing import Literal

from pydantic import Field, field_serializer

from ..nodes import LocalizedTextValue
from .schema_models import ProtocolInputModel, ProtocolOutputModel


class SoftwareIdentifierInput(ProtocolInputModel):
    """Target one registered software package by identifier."""

    registered_software_identifier: str = Field(alias="id")


class SoftwareEnablementChange(ProtocolInputModel):
    """Enable or disable one software package with revision protection."""

    is_software_enabled: bool = Field(alias="enabled")
    expected_preference_revision: int = Field(ge=0, alias="expected_revision")


class SoftwareProgramValidationInput(ProtocolInputModel):
    """Validate a candidate executable path."""

    candidate_executable_path: str = Field(min_length=1, alias="path")


class SoftwareProgramPathSaveInput(ProtocolInputModel):
    """Persist an executable path with revision protection."""

    executable_file_path: str | None = Field(min_length=1, alias="path")
    expected_preference_revision: int = Field(ge=0, alias="expected_revision")


class ExternalProgramInfo(ProtocolOutputModel):
    """Describe the configured external program and its availability."""

    executable_file_path: str | None = Field(alias="path")
    configuration_source_kind: Literal["automatic", "manual"] = Field(alias="source")
    program_version_text: str | None = Field(alias="version")
    program_availability_status: Literal["ready", "not_found", "invalid", "unsupported"] = Field(alias="status")
    download_location_url: str = Field(alias="download_url")


class SoftwareNodeGroupRecord(ProtocolOutputModel):
    """Group localized node titles under one software category."""

    group_display_name: LocalizedTextValue = Field(alias="name")
    grouped_node_count: int = Field(alias="count")
    node_title_texts: list[LocalizedTextValue] = Field(alias="titles")

    @field_serializer("group_display_name")
    def serialize_group_display_name(
        self, localized_group_title_value: LocalizedTextValue
    ) -> dict[str, str]:
        """Serialize localized group titles to the public en and zh keys."""
        return _serialize_localized_text_value(localized_group_title_value)

    @field_serializer("node_title_texts")
    def serialize_node_title_texts(
        self, localized_node_title_values: list[LocalizedTextValue]
    ) -> list[dict[str, str]]:
        """Serialize localized node titles to the public en and zh keys."""
        return [
            _serialize_localized_text_value(localized_node_title_value)
            for localized_node_title_value in localized_node_title_values
        ]


class SoftwarePackageRecord(ProtocolOutputModel):
    """Describe one installed software package and its nodes."""

    registered_software_identifier: str = Field(alias="id")
    software_display_name: LocalizedTextValue = Field(alias="name")
    software_description_text: LocalizedTextValue = Field(alias="description")
    is_software_enabled: bool = Field(alias="enabled")
    is_program_available: bool = Field(alias="available")
    external_program_info: ExternalProgramInfo | None = Field(alias="external")
    registered_node_identifiers: list[str] = Field(alias="node_ids")
    node_group_records: list[SoftwareNodeGroupRecord] = Field(alias="groups")

    @field_serializer("software_display_name", "software_description_text")
    def serialize_localized_software_text(
        self, localized_software_text_value: LocalizedTextValue
    ) -> dict[str, str]:
        """Serialize localized software names and descriptions to public keys."""
        return _serialize_localized_text_value(localized_software_text_value)


class SoftwareCatalogResponse(ProtocolOutputModel):
    """Return the current registered software catalog."""

    preference_document_revision: int = Field(alias="revision")
    software_package_records: list[SoftwarePackageRecord] = Field(alias="items")


def _serialize_localized_text_value(
    paired_localized_text_value: LocalizedTextValue,
) -> dict[str, str]:
    """Project a paired localized value onto its stable en and zh wire keys."""
    return {
        "en": paired_localized_text_value.english_text_value,
        "zh": paired_localized_text_value.chinese_text_value,
    }
