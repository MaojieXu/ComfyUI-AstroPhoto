"""Shared single-device requests and public projections."""

from typing import Literal, Self

from pydantic import MISSING, model_validator
from pydantic_core import PydanticCustomError

from ..domain.equipment import EquipmentType, ProfileStatus
from .common import InputModel, OutputModel
from .equipment_common import ListInput, NamedProfile, Notes, Page, ProductName, ProfileDetails, ProfileName, ProfileSummary, RowVersion

CfaPattern = Literal["Mono", "RGGB", "BGGR", "GRBG", "GBRG", "X-Trans", "other"]


class EquipmentListInput(ListInput):
    type: EquipmentType | MISSING = MISSING


class SpecificationsInput(InputModel):
    cfa_pattern: CfaPattern | MISSING = MISSING


class EquipmentSpecificationsPatch(InputModel):
    cfa_pattern: CfaPattern | None | MISSING = MISSING


class EquipmentSpecifications(OutputModel):
    cfa_pattern: CfaPattern | MISSING = MISSING


class EquipmentCreate(InputModel):
    equipment_type: EquipmentType
    name: ProfileName
    product_name: ProductName
    notes: Notes = None
    specifications: SpecificationsInput | MISSING = MISSING

    @model_validator(mode="after")
    def check_specifications(self) -> Self:
        if self.equipment_type != "camera" and self.specifications is not MISSING:
            raise PydanticCustomError(
                "camera_only", "Only cameras accept specifications", {"related_fields": ("equipment_type", "specifications")}
            )
        return self


class EquipmentPatch(InputModel):
    expected_version: RowVersion
    equipment_type: EquipmentType | MISSING = MISSING
    name: ProfileName | MISSING = MISSING
    product_name: ProductName | MISSING = MISSING
    notes: Notes | MISSING = MISSING
    status: ProfileStatus | MISSING = MISSING
    specifications: EquipmentSpecificationsPatch | MISSING = MISSING

    @model_validator(mode="after")
    def require_change(self) -> Self:
        # Only declared business fields count, even when MCP adds a target ID.
        changes = self.model_fields_set.intersection(EquipmentPatch.model_fields) - {"expected_version"}
        if self.specifications is not MISSING and self.specifications.cfa_pattern is MISSING:
            changes.discard("specifications")
        if not changes:
            raise PydanticCustomError("empty_patch", "Provide an equipment change")
        return self


class EquipmentSummary(ProfileSummary):
    equipment_type: EquipmentType
    product_name: ProductName


class EquipmentDetail(EquipmentSummary, ProfileDetails):
    specifications: EquipmentSpecifications
    type_change_allowed: bool
    usage_summary: list[NamedProfile]


EquipmentPage = Page[EquipmentSummary]
