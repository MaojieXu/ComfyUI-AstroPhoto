"""Flatten target IDs into MCP arguments without accepting them in HTTP bodies."""

from typing import Self

from pydantic import MISSING, Field, model_validator
from pydantic_core import PydanticCustomError

from ...schemas.equipment import EquipmentProfilePatchInput
from ...schemas.equipment_common import (
    EquipmentDeletionInput,
    EquipmentProfileNameValue,
    EquipmentUsageInput,
)
from ...schemas.equipment_setup import EquipmentSetupPatchSelectionInput, EquipmentSetupUsageInput
from ...schemas.schema_models import ProtocolInputModel, ResourceIdentifierValue


class EquipmentWriteTarget(ProtocolInputModel):
    """Identify equipment by its integer identifier for one write."""

    target_resource_identifier: ResourceIdentifierValue = Field(alias="id")


class EquipmentReadTarget(
    ProtocolInputModel,
    json_schema_extra={"oneOf": [{"required": ["id"]}, {"required": ["name"]}]},
):
    """Select an equipment read target by integer identifier or exact name."""

    target_resource_identifier: ResourceIdentifierValue | MISSING = Field(default=MISSING, alias="id")
    target_resource_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="name")

    @model_validator(mode="after")
    def validate_read_target(self) -> Self:
        """Require exactly one of id or name."""
        if (self.target_resource_identifier is MISSING) == (self.target_resource_name is MISSING):
            validation_reason_code = "target_required" if self.target_resource_identifier is MISSING else "target_exclusive"
            raise PydanticCustomError(
                validation_reason_code,
                "Provide exactly one of id or name",
                {"related_fields": ("id", "name")},
            )
        return self

    @property
    def equipment_target_value(self) -> int | str:
        """Return the selected equipment identifier or exact name."""
        if self.target_resource_identifier is not MISSING:
            return self.target_resource_identifier
        assert self.target_resource_name is not MISSING
        return self.target_resource_name


class EquipmentUpdateInput(EquipmentProfilePatchInput, EquipmentWriteTarget):
    """Apply a declared equipment patch to one integer identifier."""

    pass


class SetupUpdateInput(EquipmentSetupPatchSelectionInput, EquipmentWriteTarget):
    """Apply a declared setup patch to one integer identifier."""

    pass


class EquipmentUsageQueryInput(EquipmentUsageInput, EquipmentReadTarget):
    """Request equipment usage for one read target."""

    pass


class SetupUsageQueryInput(EquipmentSetupUsageInput, EquipmentReadTarget):
    """Request setup usage for one read target."""

    pass


class ResourceDeleteInput(EquipmentDeletionInput, EquipmentWriteTarget):
    """Delete one explicitly confirmed equipment or setup record."""

    pass
