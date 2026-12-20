"""Equipment setup requests and public membership projections."""

from typing import Literal, Self

from pydantic import MISSING, ConfigDict, Field, NonNegativeInt, model_validator
from pydantic_core import PydanticCustomError

from ..domain.equipment import EquipmentType, ProfileStatus
from .common import InputModel, OutputModel, ResourceId
from .equipment import EquipmentSummary
from .equipment_common import ListInput, Notes, Page, PageInput, ProfileDetails, ProfileName, ProfileSummary, RowVersion

SetupListInput = ListInput
SetupUsageInput = PageInput


class SetupCreate(InputModel):
    name: ProfileName
    camera_id: ResourceId
    notes: Notes = None
    primary_optics_id: ResourceId | None = None
    optical_accessory_ids: list[ResourceId] = Field(default_factory=list)
    filter_ids: list[ResourceId] = Field(default_factory=list)
    other_ids: list[ResourceId] = Field(default_factory=list)


class SetupMemberIds(InputModel):
    camera_id: ResourceId | MISSING = MISSING
    primary_optics_id: ResourceId | None | MISSING = MISSING
    optical_accessory_ids: list[ResourceId] | MISSING = MISSING
    filter_ids: list[ResourceId] | MISSING = MISSING
    other_ids: list[ResourceId] | MISSING = MISSING


class SetupPatch(SetupMemberIds):
    expected_version: RowVersion
    name: ProfileName | MISSING = MISSING
    notes: Notes | MISSING = MISSING
    status: ProfileStatus | MISSING = MISSING

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set - {"expected_version", "id"}:
            raise PydanticCustomError("empty_patch", "Provide a setup change")
        return self


MEMBER_NAMES = {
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
    def check_selectors(self) -> Self:
        for ids, names in MEMBER_NAMES.items():
            if ids in self.model_fields_set and names in self.model_fields_set:
                raise PydanticCustomError("selector_exclusive", f"Choose either {ids} or {names}", {"related_fields": (ids, names)})
        return self


_EXCLUSIVE = [{"not": {"required": [ids, names]}} for ids, names in MEMBER_NAMES.items()]


class SetupCreateSelection(SetupSelection):
    model_config = ConfigDict(json_schema_extra={"allOf": _EXCLUSIVE, "anyOf": [{"required": ["camera"]}, {"required": ["camera_id"]}]})
    name: ProfileName
    notes: Notes = None

    @model_validator(mode="after")
    def require_camera(self) -> Self:
        if self.camera is MISSING and self.camera_id is MISSING:
            raise PydanticCustomError("camera_required", "Provide camera or camera_id", {"related_fields": ("camera_id", "camera")})
        return self


class SetupPatchSelection(SetupPatch, SetupSelection):
    model_config = ConfigDict(json_schema_extra={"allOf": _EXCLUSIVE})


class SetupMemberNames(OutputModel):
    camera: ProfileName
    primary_optics: ProfileName | None
    accessories: list[ProfileName]
    filters: list[ProfileName]
    others: list[ProfileName]


class SetupComponent(OutputModel):
    role: EquipmentType
    position: NonNegativeInt
    equipment: EquipmentSummary


class SetupBlocker(OutputModel):
    code: Literal["setup_inactive", "camera_inactive", "primary_optics_inactive", "optical_accessory_inactive"]
    equipment_id: ResourceId | None

    @model_validator(mode="after")
    def check_target(self) -> Self:
        if (self.code == "setup_inactive") != (self.equipment_id is None):
            raise ValueError("Only the setup itself has no equipment ID")
        return self


class SetupWarning(OutputModel):
    code: Literal["filter_inactive", "other_inactive"]
    equipment_id: ResourceId


class SetupAvailability(OutputModel):
    available: bool
    blockers: list[SetupBlocker]
    warnings: list[SetupWarning]

    @model_validator(mode="after")
    def check_availability(self) -> Self:
        if self.available == bool(self.blockers):
            raise ValueError("Availability disagrees with blocking reasons")
        return self


class SetupSummary(ProfileSummary):
    summary: SetupMemberNames
    availability: SetupAvailability


class SetupDetail(SetupSummary, ProfileDetails):
    components: list[SetupComponent]


SetupPage = Page[SetupSummary]
