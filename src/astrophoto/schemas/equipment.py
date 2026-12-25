"""Shared single-device requests and public projections."""

from typing import Literal, Self

from pydantic import MISSING, Field, model_validator
from pydantic_core import PydanticCustomError

from ..domain.equipment import EquipmentTypeKind, ProfileStatusKind
from .equipment_common import (
    CursorPageResponse,
    EquipmentListQueryInput,
    EquipmentNotesValue,
    EquipmentProductNameValue,
    EquipmentProfileDetailsRecord,
    EquipmentProfileNameValue,
    NamedProfileReference,
    RecordRowVersionValue,
    StoredProfileSummaryRecord,
)
from .schema_models import ProtocolInputModel, ProtocolOutputModel

type ColorFilterArrayPatternValue = Literal["Mono", "RGGB", "BGGR", "GRBG", "GBRG", "X-Trans", "other"]


class EquipmentListInput(EquipmentListQueryInput):
    """List equipment profiles with an optional equipment-type filter."""

    equipment_type_filter: EquipmentTypeKind | MISSING = Field(default=MISSING, alias="type")


class CameraSpecificationsInput(ProtocolInputModel):
    """Accept optional camera sensor specifications."""

    color_filter_array_pattern: ColorFilterArrayPatternValue | MISSING = Field(
        default=MISSING,
        alias="cfa_pattern",
    )


class EquipmentSpecificationsPatch(ProtocolInputModel):
    """Accept an explicit equipment-specification update."""

    color_filter_array_pattern: ColorFilterArrayPatternValue | None | MISSING = Field(
        default=MISSING,
        alias="cfa_pattern",
    )


class EquipmentSpecificationsRecord(ProtocolOutputModel):
    """Expose known camera sensor specifications."""

    color_filter_array_pattern: ColorFilterArrayPatternValue | MISSING = Field(
        default=MISSING,
        alias="cfa_pattern",
    )


class EquipmentProfileCreateInput(ProtocolInputModel):
    """Validate a new equipment profile request."""

    equipment_type_kind: EquipmentTypeKind = Field(alias="equipment_type")
    profile_display_name: EquipmentProfileNameValue = Field(alias="name")
    product_name_text: EquipmentProductNameValue = Field(alias="product_name")
    profile_notes_text: EquipmentNotesValue = Field(default=None, alias="notes")
    camera_specifications_input: CameraSpecificationsInput | MISSING = Field(
        default=MISSING,
        alias="specifications",
    )

    @model_validator(mode="after")
    def validate_equipment_specifications(self) -> Self:
        """Reject specifications on non-camera equipment."""
        if self.equipment_type_kind != "camera" and self.camera_specifications_input is not MISSING:
            raise PydanticCustomError(
                "camera_only", "Only cameras accept specifications", {"related_fields": ("equipment_type", "specifications")}
            )
        return self


class EquipmentProfilePatchInput(ProtocolInputModel):
    """Validate an equipment profile patch with revision protection."""

    expected_profile_version: RecordRowVersionValue = Field(alias="expected_version")
    equipment_type_kind: EquipmentTypeKind | MISSING = Field(default=MISSING, alias="equipment_type")
    profile_display_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="name")
    product_name_text: EquipmentProductNameValue | MISSING = Field(default=MISSING, alias="product_name")
    profile_notes_text: EquipmentNotesValue | MISSING = Field(default=MISSING, alias="notes")
    profile_status_kind: ProfileStatusKind | MISSING = Field(default=MISSING, alias="status")
    camera_specifications_patch: EquipmentSpecificationsPatch | MISSING = Field(
        default=MISSING,
        alias="specifications",
    )

    @model_validator(mode="after")
    def validate_equipment_change(self) -> Self:
        """Reject patches that contain no declared business change."""
        # Only declared business fields count, even when MCP adds a target ID.
        declared_business_change_fields = self.model_fields_set.intersection(
            EquipmentProfilePatchInput.model_fields
        ) - {"expected_profile_version"}
        if (
            self.camera_specifications_patch is not MISSING
            and self.camera_specifications_patch.color_filter_array_pattern is MISSING
        ):
            declared_business_change_fields.discard("camera_specifications_patch")
        if not declared_business_change_fields:
            raise PydanticCustomError("empty_patch", "Provide an equipment change")
        return self


class EquipmentProfileSummaryRecord(StoredProfileSummaryRecord):
    """Summarize one equipment profile."""

    equipment_type_kind: EquipmentTypeKind = Field(alias="equipment_type")
    product_name_text: EquipmentProductNameValue = Field(alias="product_name")


class EquipmentProfileDetailRecord(EquipmentProfileSummaryRecord, EquipmentProfileDetailsRecord):
    """Expose full equipment details and usage relationships."""

    equipment_specifications_record: EquipmentSpecificationsRecord = Field(alias="specifications")
    is_equipment_type_change_allowed: bool = Field(alias="type_change_allowed")
    equipment_usage_references: list[NamedProfileReference] = Field(alias="usage_summary")


class EquipmentPageResponse(CursorPageResponse[EquipmentProfileSummaryRecord]):
    """Return one cursor-paginated page of equipment profile summaries."""
