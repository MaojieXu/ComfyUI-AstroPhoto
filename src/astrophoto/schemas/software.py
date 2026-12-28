"""Software configuration requests and public projection models."""

from typing import Literal

from pydantic import Field, field_serializer, model_validator

from ..nodes import LocalizedTextValue, SoftwareSettingValue
from .schema_models import ProtocolInputModel, ProtocolOutputModel


class SoftwareIdentifierInput(ProtocolInputModel):
    """Target one registered software package by identifier."""

    registered_software_identifier: str = Field(alias="id")


class SoftwareProductRequest(ProtocolInputModel):
    """Target a fixed operation on the saved executable only."""

    product_action_name: Literal["inspect", "refresh", "download", "activate", "progress"] = Field(alias="action")
    activation_code_text: str | None = Field(default=None, alias="code", pattern="^[a-zA-Z]{8}$", repr=False)


class SoftwareProductStatus(ProtocolOutputModel):
    """Expose product status without account identifiers."""

    product_display_name: str = Field(alias="name")
    product_status_name: str = Field(alias="status")
    installed_model_version: str | None = Field(default=None, alias="installed")
    latest_model_version: str | None = Field(default=None, alias="latest")
    remaining_trial_days: int | None = Field(default=None,alias="days")
    licensed_model_versions: list[float] = Field(default_factory=list,alias="versions")


class SoftwareDeviceRecord(ProtocolOutputModel):
    """Describe a detected device and its persisted selection."""

    device_selection_index: int = Field(alias="index")
    device_display_name: str = Field(alias="name")


class SoftwareProductResponse(ProtocolOutputModel):
    """Return public product information or current download counters."""

    software_product_records: list[SoftwareProductStatus] = Field(default_factory=list,alias="products")
    compute_device_records: list[SoftwareDeviceRecord] = Field(default_factory=list,alias="devices")
    downloaded_model_bytes: int | None = Field(default=None,alias="received")
    expected_model_bytes: int | None = Field(default=None,alias="total")


class SoftwareEnablementChange(ProtocolInputModel):
    """Enable or disable one software package with revision protection."""

    is_software_enabled: bool = Field(alias="enabled")
    expected_preference_revision: int = Field(ge=0, alias="expected_revision")


class SoftwareProgramValidationInput(ProtocolInputModel):
    """Validate a candidate executable path."""

    candidate_executable_path: str = Field(min_length=1, alias="path")


class SoftwareProgramSaveInput(ProtocolInputModel):
    """Save path and runtime edits together without resetting omitted fields."""

    executable_file_path: str | None = Field(default=None, min_length=1, alias="path")
    setting_changes_by_id: dict[str, SoftwareSettingValue] = Field(default_factory=dict, alias="settings")
    expected_preference_revision: int = Field(ge=0, alias="expected_revision")

    @model_validator(mode="after")
    def validate_program_changes(self) -> "SoftwareProgramSaveInput":
        """Require an explicit path selection or at least one setting."""
        if "executable_file_path" not in self.model_fields_set and not self.setting_changes_by_id:
            raise ValueError("Missing software changes")
        return self


class ExternalProgramInfo(ProtocolOutputModel):
    """Describe the configured external program and its availability."""

    executable_file_path: str | None = Field(alias="path")
    configuration_source_kind: Literal["automatic", "manual"] = Field(alias="source")
    program_version_text: str | None = Field(alias="version")
    program_availability_status: Literal["ready", "not_found", "invalid", "unsupported"] = Field(alias="status")
    download_location_url: str = Field(alias="download_url")
    product_management_kind: Literal["licenses", "plugins", "models"] | None = Field(default=None, alias="product_management")


class SoftwareNodeGroupRecord(ProtocolOutputModel):
    """Group localized node titles under one software category."""

    group_display_name: LocalizedTextValue = Field(alias="name")
    grouped_node_count: int = Field(alias="count")
    node_title_texts: list[LocalizedTextValue] = Field(alias="titles")

    @field_serializer("group_display_name")
    def serialize_group_display_name(self, localized_group_title_value: LocalizedTextValue) -> dict[str, str]:
        """Serialize localized group titles to the public en and zh keys."""
        return _serialize_localized_text_value(localized_group_title_value)

    @field_serializer("node_title_texts")
    def serialize_node_title_texts(self, localized_node_title_values: list[LocalizedTextValue]) -> list[dict[str, str]]:
        """Serialize localized node titles to the public en and zh keys."""
        return [_serialize_localized_text_value(localized_node_title_value) for localized_node_title_value in localized_node_title_values]


class SoftwareSettingRecord(ProtocolOutputModel):
    """Project one declared control and its effective preference."""

    program_setting_id: str = Field(alias="id")
    setting_control_kind: Literal["toggle", "select", "integer"] = Field(alias="control")
    setting_title_text: LocalizedTextValue = Field(alias="title")
    setting_description_text: LocalizedTextValue = Field(alias="description")
    default_setting_value: SoftwareSettingValue = Field(alias="default")
    current_setting_value: SoftwareSettingValue = Field(alias="value")
    choice_option_values: list[int] = Field(alias="choices")
    minimum_allowed_value: int | None = Field(alias="min")
    maximum_allowed_value: int | None = Field(alias="max")
    setting_unit_name: Literal["seconds"] | None = Field(alias="unit")
    is_advanced_setting: bool = Field(alias="advanced")

    @field_serializer("setting_title_text", "setting_description_text")
    def serialize_setting_text(self, localized_setting_text: LocalizedTextValue) -> dict[str, str]:
        """Return both supported languages for the software settings form."""
        return _serialize_localized_text_value(localized_setting_text)


class SoftwarePackageRecord(ProtocolOutputModel):
    """Describe one installed software package and its nodes."""

    registered_software_identifier: str = Field(alias="id")
    software_display_name: LocalizedTextValue = Field(alias="name")
    software_description_text: LocalizedTextValue = Field(alias="description")
    is_software_enabled: bool = Field(alias="enabled")
    is_program_available: bool = Field(alias="available")
    external_program_info: ExternalProgramInfo | None = Field(alias="external")
    program_setting_records: list[SoftwareSettingRecord] = Field(default_factory=list, alias="settings")
    registered_node_identifiers: list[str] = Field(alias="node_ids")
    node_group_records: list[SoftwareNodeGroupRecord] = Field(alias="groups")

    @field_serializer("software_display_name", "software_description_text")
    def serialize_localized_software_text(self, localized_software_text_value: LocalizedTextValue) -> dict[str, str]:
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
