"""Equipment setup requests and public membership projections."""

from typing import Literal, NamedTuple, Self

from pydantic import MISSING, Field, NonNegativeInt, model_validator
from pydantic_core import PydanticCustomError

from ..domain.equipment import EquipmentTypeKind, ProfileStatusKind
from .equipment import EquipmentProfileSummaryRecord
from .equipment_common import (
    CursorPageInput,
    CursorPageResponse,
    EquipmentListQueryInput,
    EquipmentNotesValue,
    EquipmentProfileDetailsRecord,
    EquipmentProfileNameValue,
    RecordRowVersionValue,
    StoredProfileSummaryRecord,
)
from .schema_models import ProtocolInputModel, ProtocolOutputModel, ResourceIdentifierValue


class EquipmentSetupListInput(EquipmentListQueryInput):
    """List equipment setups with shared search and pagination controls."""


class EquipmentSetupUsageInput(CursorPageInput):
    """Read one cursor-paginated page of setup usage."""


class EquipmentSetupCreateInput(ProtocolInputModel):
    """Validate a new equipment setup with stable member identifiers."""

    profile_display_name: EquipmentProfileNameValue = Field(alias="name")
    camera_profile_identifier: ResourceIdentifierValue = Field(alias="camera_id")
    profile_notes_text: EquipmentNotesValue = Field(default=None, alias="notes")
    primary_optics_profile_identifier: ResourceIdentifierValue | None = Field(default=None, alias="primary_optics_id")
    optical_accessory_profile_identifiers: list[ResourceIdentifierValue] = Field(default_factory=list, alias="optical_accessory_ids")
    filter_profile_identifiers: list[ResourceIdentifierValue] = Field(default_factory=list, alias="filter_ids")
    other_profile_identifiers: list[ResourceIdentifierValue] = Field(default_factory=list, alias="other_ids")


class EquipmentSetupMemberIdentifiersInput(ProtocolInputModel):
    """Accept optional member identifiers for each equipment role."""

    camera_profile_identifier: ResourceIdentifierValue | MISSING = Field(default=MISSING, alias="camera_id")
    primary_optics_profile_identifier: ResourceIdentifierValue | None | MISSING = Field(default=MISSING, alias="primary_optics_id")
    optical_accessory_profile_identifiers: list[ResourceIdentifierValue] | MISSING = Field(
        default=MISSING,
        alias="optical_accessory_ids",
    )
    filter_profile_identifiers: list[ResourceIdentifierValue] | MISSING = Field(default=MISSING, alias="filter_ids")
    other_profile_identifiers: list[ResourceIdentifierValue] | MISSING = Field(default=MISSING, alias="other_ids")


class EquipmentSetupPatchInput(EquipmentSetupMemberIdentifiersInput):
    """Validate a setup patch with revision protection."""

    expected_profile_version: RecordRowVersionValue = Field(alias="expected_version")
    profile_display_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="name")
    profile_notes_text: EquipmentNotesValue | MISSING = Field(default=MISSING, alias="notes")
    profile_status_kind: ProfileStatusKind | MISSING = Field(default=MISSING, alias="status")

    @model_validator(mode="after")
    def validate_setup_change(self) -> Self:
        """Reject patches that contain no declared setup change."""
        business_field_names = EquipmentSetupPatchInput.model_fields.keys() | EquipmentSetupMemberSelectionInput.model_fields.keys()
        declared_business_change_fields = self.model_fields_set.intersection(business_field_names) - {"expected_profile_version"}
        if not declared_business_change_fields:
            raise PydanticCustomError("empty_patch", "Provide a setup change")
        return self


class SetupMemberSelectorRecord(NamedTuple):
    """Pair model attributes with the public ID and name selectors for one role."""

    identifier_attribute_name: str
    profile_name_attribute: str
    public_identifier_field: str
    public_name_field: str


SETUP_MEMBER_SELECTORS_BY_ROLE: dict[EquipmentTypeKind, SetupMemberSelectorRecord] = {
    "camera": SetupMemberSelectorRecord("camera_profile_identifier", "camera_profile_name", "camera_id", "camera"),
    "primary_optics": SetupMemberSelectorRecord(
        "primary_optics_profile_identifier",
        "primary_optics_profile_name",
        "primary_optics_id",
        "primary_optics",
    ),
    "optical_accessory": SetupMemberSelectorRecord(
        "optical_accessory_profile_identifiers",
        "optical_accessory_profile_names",
        "optical_accessory_ids",
        "optical_accessories",
    ),
    "filter": SetupMemberSelectorRecord("filter_profile_identifiers", "filter_profile_names", "filter_ids", "filters"),
    "other": SetupMemberSelectorRecord("other_profile_identifiers", "other_profile_names", "other_ids", "others"),
}


class EquipmentSetupMemberSelectionInput(EquipmentSetupMemberIdentifiersInput):
    """Choose exact names or stable IDs independently for each role."""

    camera_profile_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="camera")
    primary_optics_profile_name: EquipmentProfileNameValue | None | MISSING = Field(
        default=MISSING,
        alias="primary_optics",
    )
    optical_accessory_profile_names: list[EquipmentProfileNameValue] | MISSING = Field(
        default=MISSING,
        alias="optical_accessories",
    )
    filter_profile_names: list[EquipmentProfileNameValue] | MISSING = Field(default=MISSING, alias="filters")
    other_profile_names: list[EquipmentProfileNameValue] | MISSING = Field(default=MISSING, alias="others")

    @model_validator(mode="after")
    def validate_member_selectors(self) -> Self:
        """Reject simultaneous identifier and name selection for one role."""
        for member_selector_fields in SETUP_MEMBER_SELECTORS_BY_ROLE.values():
            if (
                member_selector_fields.identifier_attribute_name in self.model_fields_set
                and member_selector_fields.profile_name_attribute in self.model_fields_set
            ):
                public_identifier_field = member_selector_fields.public_identifier_field
                public_name_field = member_selector_fields.public_name_field
                raise PydanticCustomError(
                    "selector_exclusive",
                    f"Choose either {public_identifier_field} or {public_name_field}",
                    {"related_fields": (public_identifier_field, public_name_field)},
                )
        return self


_EXCLUSIVE_MEMBER_SELECTOR_RULES = [
    {"not": {"required": [member_selector_fields.public_identifier_field, member_selector_fields.public_name_field]}}
    for member_selector_fields in SETUP_MEMBER_SELECTORS_BY_ROLE.values()
]


class EquipmentSetupCreateSelectionInput(
    EquipmentSetupMemberSelectionInput,
    json_schema_extra={
        "allOf": _EXCLUSIVE_MEMBER_SELECTOR_RULES,
        "anyOf": [{"required": ["camera"]}, {"required": ["camera_id"]}],
    },
):
    """Accept a setup creation selector and require a camera choice."""

    profile_display_name: EquipmentProfileNameValue = Field(alias="name")
    profile_notes_text: EquipmentNotesValue = Field(default=None, alias="notes")

    @model_validator(mode="after")
    def validate_setup_camera(self) -> Self:
        """Require a camera identifier or exact camera profile name."""
        if self.camera_profile_name is MISSING and self.camera_profile_identifier is MISSING:
            raise PydanticCustomError("camera_required", "Provide camera or camera_id", {"related_fields": ("camera_id", "camera")})
        return self


class EquipmentSetupPatchSelectionInput(
    EquipmentSetupPatchInput,
    EquipmentSetupMemberSelectionInput,
    json_schema_extra={"allOf": _EXCLUSIVE_MEMBER_SELECTOR_RULES},
):
    """Accept partial setup updates selected by IDs or exact names."""


class EquipmentSetupMemberNamesRecord(ProtocolOutputModel):
    """Expose resolved member names grouped by equipment role."""

    camera_profile_name: EquipmentProfileNameValue = Field(alias="camera")
    primary_optics_profile_name: EquipmentProfileNameValue | None = Field(alias="primary_optics")
    optical_accessory_profile_names: list[EquipmentProfileNameValue] = Field(alias="accessories")
    filter_profile_names: list[EquipmentProfileNameValue] = Field(alias="filters")
    other_profile_names: list[EquipmentProfileNameValue] = Field(alias="others")


class EquipmentSetupComponentRecord(ProtocolOutputModel):
    """Describe one ordered equipment member in a setup."""

    member_role_kind: EquipmentTypeKind = Field(alias="role")
    component_position_index: NonNegativeInt = Field(alias="position")
    equipment_profile_summary: EquipmentProfileSummaryRecord = Field(alias="equipment")


class EquipmentSetupBlockerRecord(ProtocolOutputModel):
    """Explain why a setup or one of its members blocks availability."""

    blocker_reason_code: Literal["setup_inactive", "camera_inactive", "primary_optics_inactive", "optical_accessory_inactive"] = Field(
        alias="code"
    )
    blocking_equipment_identifier: ResourceIdentifierValue | None = Field(alias="equipment_id")

    @model_validator(mode="after")
    def validate_blocker_target(self) -> Self:
        """Require an equipment identifier for member-level blockers."""
        if (self.blocker_reason_code == "setup_inactive") != (self.blocking_equipment_identifier is None):
            raise ValueError("Only the setup itself has no equipment ID")
        return self


class EquipmentSetupWarningRecord(ProtocolOutputModel):
    """Report one inactive member warning for an available setup."""

    warning_reason_code: Literal["filter_inactive", "other_inactive"] = Field(alias="code")
    affected_equipment_identifier: ResourceIdentifierValue = Field(alias="equipment_id")


class EquipmentSetupAvailabilityRecord(ProtocolOutputModel):
    """Report whether a setup is available and why."""

    is_setup_available: bool = Field(alias="available")
    equipment_setup_blockers: list[EquipmentSetupBlockerRecord] = Field(alias="blockers")
    equipment_setup_warnings: list[EquipmentSetupWarningRecord] = Field(alias="warnings")

    @model_validator(mode="after")
    def validate_setup_availability(self) -> Self:
        """Require availability to agree with declared blockers."""
        if self.is_setup_available == bool(self.equipment_setup_blockers):
            raise ValueError("Availability disagrees with blocking reasons")
        return self


class EquipmentSetupSummaryRecord(StoredProfileSummaryRecord):
    """Summarize a setup, its members, and its availability."""

    member_name_summary: EquipmentSetupMemberNamesRecord = Field(alias="summary")
    setup_availability_report: EquipmentSetupAvailabilityRecord = Field(alias="availability")


class EquipmentSetupDetailRecord(EquipmentSetupSummaryRecord, EquipmentProfileDetailsRecord):
    """Expose complete setup details and ordered member components."""

    ordered_setup_components: list[EquipmentSetupComponentRecord] = Field(alias="components")


class EquipmentSetupPageResponse(CursorPageResponse[EquipmentSetupSummaryRecord]):
    """Return one cursor-paginated page of equipment setup summaries."""
