"""Shared single-device requests and public projections."""

from typing import Literal, Self

from pydantic import MISSING, model_validator
from pydantic_core import PydanticCustomError

from ..domain.equipment import EquipmentTypeKind, ProfileStatusKind
from .schema_models import InputModel, OutputModel
from .equipment_common import ListInput, NamedProfile, Notes, Page, ProductName, ProfileDetails, ProfileName, ProfileSummary, RowVersion

CfaPattern = Literal["Mono", "RGGB", "BGGR", "GRBG", "GBRG", "X-Trans", "other"]


class EquipmentListInput(ListInput):
    """List equipment profiles with an optional equipment-type filter."""

    type: EquipmentTypeKind | MISSING = MISSING


class SpecificationsInput(InputModel):
    """Accept optional camera sensor specifications."""

    cfa_pattern: CfaPattern | MISSING = MISSING


class EquipmentSpecificationsPatch(InputModel):
    """Accept an explicit equipment-specification update."""

    cfa_pattern: CfaPattern | None | MISSING = MISSING


class EquipmentSpecifications(OutputModel):
    """Expose known camera sensor specifications."""

    cfa_pattern: CfaPattern | MISSING = MISSING


class EquipmentCreate(InputModel):
    """Validate a new equipment profile request."""

    equipment_type: EquipmentTypeKind
    name: ProfileName
    product_name: ProductName
    notes: Notes = None
    specifications: SpecificationsInput | MISSING = MISSING

    @model_validator(mode="after")
    def validate_equipment_specifications(self) -> Self:
        """Reject specifications on non-camera equipment."""
        if self.equipment_type != "camera" and self.specifications is not MISSING:
            raise PydanticCustomError(
                "camera_only", "Only cameras accept specifications", {"related_fields": ("equipment_type", "specifications")}
            )
        return self


class EquipmentPatch(InputModel):
    """Validate an equipment profile patch with revision protection."""

    expected_version: RowVersion
    equipment_type: EquipmentTypeKind | MISSING = MISSING
    name: ProfileName | MISSING = MISSING
    product_name: ProductName | MISSING = MISSING
    notes: Notes | MISSING = MISSING
    status: ProfileStatusKind | MISSING = MISSING
    specifications: EquipmentSpecificationsPatch | MISSING = MISSING

    @model_validator(mode="after")
    def validate_equipment_change(self) -> Self:
        """Reject patches that contain no declared business change."""
        # Only declared business fields count, even when MCP adds a target ID.
        declared_business_change_fields = self.model_fields_set.intersection(
            EquipmentPatch.model_fields
        ) - {"expected_version"}
        if self.specifications is not MISSING and self.specifications.cfa_pattern is MISSING:
            declared_business_change_fields.discard("specifications")
        if not declared_business_change_fields:
            raise PydanticCustomError("empty_patch", "Provide an equipment change")
        return self


class EquipmentSummary(ProfileSummary):
    """Summarize one equipment profile."""

    equipment_type: EquipmentTypeKind
    product_name: ProductName


class EquipmentDetail(EquipmentSummary, ProfileDetails):
    """Expose full equipment details and usage relationships."""

    specifications: EquipmentSpecifications
    type_change_allowed: bool
    usage_summary: list[NamedProfile]


EquipmentPage = Page[EquipmentSummary]
