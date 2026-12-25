"""Equipment setup requests and public membership projections."""

from typing import Literal, Self

from pydantic import MISSING, ConfigDict, Field, NonNegativeInt, model_validator
from pydantic_core import PydanticCustomError

from ..domain.equipment import EquipmentTypeKind, ProfileStatusKind
from .schema_models import InputModel, OutputModel, ResourceId
from .equipment import EquipmentSummary
from .equipment_common import ListInput, Notes, Page, PageInput, ProfileDetails, ProfileName, ProfileSummary, RowVersion

SetupListInput = ListInput
SetupUsageInput = PageInput


class SetupCreate(InputModel):
    """Validate a new equipment setup with stable member identifiers."""

    name: ProfileName
    camera_id: ResourceId
    notes: Notes = None
    primary_optics_id: ResourceId | None = None
    optical_accessory_ids: list[ResourceId] = Field(default_factory=list)
    filter_ids: list[ResourceId] = Field(default_factory=list)
    other_ids: list[ResourceId] = Field(default_factory=list)


class SetupMemberIds(InputModel):
    """Accept optional member identifiers for each equipment role."""

    camera_id: ResourceId | MISSING = MISSING
    primary_optics_id: ResourceId | None | MISSING = MISSING
    optical_accessory_ids: list[ResourceId] | MISSING = MISSING
    filter_ids: list[ResourceId] | MISSING = MISSING
    other_ids: list[ResourceId] | MISSING = MISSING


class SetupPatch(SetupMemberIds):
    """Validate a setup patch with revision protection."""

    expected_version: RowVersion
    name: ProfileName | MISSING = MISSING
    notes: Notes | MISSING = MISSING
    status: ProfileStatusKind | MISSING = MISSING

    @model_validator(mode="after")
    def validate_setup_change(self) -> Self:
        """Reject patches that contain no declared setup change."""
        if not self.model_fields_set - {"expected_version", "id"}:
            raise PydanticCustomError("empty_patch", "Provide a setup change")
        return self


MEMBER_NAME_FIELDS_BY_IDENTIFIER = {
    "camera_id": "camera",
    "primary_optics_id": "primary_optics",
    "optical_accessory_ids": "optical_accessories",
    "filter_ids": "filters",
    "other_ids": "others",
}


class SetupSelection(SetupMemberIds):
    """Choose exact names or stable IDs independently for each role."""

    camera: ProfileName | MISSING = MISSING
    primary_optics: ProfileName | None | MISSING = MISSING
    optical_accessories: list[ProfileName] | MISSING = MISSING
    filters: list[ProfileName] | MISSING = MISSING
    others: list[ProfileName] | MISSING = MISSING

    @model_validator(mode="after")
    def validate_member_selectors(self) -> Self:
        """Reject simultaneous identifier and name selection for one role."""
        for member_identifier_field, member_profile_name_field in MEMBER_NAME_FIELDS_BY_IDENTIFIER.items():
            if (
                member_identifier_field in self.model_fields_set
                and member_profile_name_field in self.model_fields_set
            ):
                raise PydanticCustomError(
                    "selector_exclusive",
                    f"Choose either {member_identifier_field} or {member_profile_name_field}",
                    {
                        "related_fields": (
                            member_identifier_field,
                            member_profile_name_field,
                        )
                    },
                )
        return self


_EXCLUSIVE_MEMBER_SELECTOR_RULES = [
    {
        "not": {
            "required": [
                member_identifier_field,
                member_profile_name_field,
            ]
        }
    }
    for member_identifier_field, member_profile_name_field in MEMBER_NAME_FIELDS_BY_IDENTIFIER.items()
]


class SetupCreateSelection(SetupSelection):
    """Accept a setup creation selector and require a camera choice."""

    model_config = ConfigDict(
        json_schema_extra={
            "allOf": _EXCLUSIVE_MEMBER_SELECTOR_RULES,
            "anyOf": [{"required": ["camera"]}, {"required": ["camera_id"]}],
        }
    )
    name: ProfileName
    notes: Notes = None

    @model_validator(mode="after")
    def validate_setup_camera(self) -> Self:
        """Require a camera identifier or exact camera profile name."""
        if self.camera is MISSING and self.camera_id is MISSING:
            raise PydanticCustomError("camera_required", "Provide camera or camera_id", {"related_fields": ("camera_id", "camera")})
        return self


class SetupPatchSelection(SetupPatch, SetupSelection):
    """Accept partial setup updates selected by IDs or exact names."""

    model_config = ConfigDict(json_schema_extra={"allOf": _EXCLUSIVE_MEMBER_SELECTOR_RULES})


class SetupMemberNames(OutputModel):
    """Expose resolved member names grouped by equipment role."""

    camera: ProfileName
    primary_optics: ProfileName | None
    accessories: list[ProfileName]
    filters: list[ProfileName]
    others: list[ProfileName]


class SetupComponent(OutputModel):
    """Describe one ordered equipment member in a setup."""

    role: EquipmentTypeKind
    position: NonNegativeInt
    equipment: EquipmentSummary


class SetupBlocker(OutputModel):
    """Explain why a setup or one of its members blocks availability."""

    code: Literal["setup_inactive", "camera_inactive", "primary_optics_inactive", "optical_accessory_inactive"]
    equipment_id: ResourceId | None

    @model_validator(mode="after")
    def validate_blocker_target(self) -> Self:
        """Require an equipment identifier for member-level blockers."""
        if (self.code == "setup_inactive") != (self.equipment_id is None):
            raise ValueError("Only the setup itself has no equipment ID")
        return self


class SetupWarning(OutputModel):
    """Report one inactive member warning for an available setup."""

    code: Literal["filter_inactive", "other_inactive"]
    equipment_id: ResourceId


class SetupAvailability(OutputModel):
    """Report whether a setup is available and why."""

    available: bool
    blockers: list[SetupBlocker]
    warnings: list[SetupWarning]

    @model_validator(mode="after")
    def validate_setup_availability(self) -> Self:
        """Require availability to agree with declared blockers."""
        if self.available == bool(self.blockers):
            raise ValueError("Availability disagrees with blocking reasons")
        return self


class SetupSummary(ProfileSummary):
    """Summarize a setup, its members, and its availability."""

    summary: SetupMemberNames
    availability: SetupAvailability


class SetupDetail(SetupSummary, ProfileDetails):
    """Expose complete setup details and ordered member components."""

    components: list[SetupComponent]


SetupPage = Page[SetupSummary]
