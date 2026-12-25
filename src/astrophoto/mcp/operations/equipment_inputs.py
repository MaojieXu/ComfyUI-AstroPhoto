"""Flatten target IDs into MCP arguments without accepting them in HTTP bodies."""

from typing import Self

from pydantic import MISSING, ConfigDict, model_validator
from pydantic_core import PydanticCustomError

from ...schemas.schema_models import InputModel, ResourceId
from ...schemas.equipment import EquipmentPatch
from ...schemas.equipment_common import DeleteInput, EquipmentUsageInput, ProfileName
from ...schemas.equipment_setup import SetupPatchSelection, SetupUsageInput


class EquipmentWriteTarget(InputModel):
    """Identify equipment by its integer identifier for one write."""

    id: ResourceId


class EquipmentReadTarget(InputModel):
    """Select an equipment read target by integer identifier or exact name."""

    model_config = ConfigDict(json_schema_extra={"oneOf": [{"required": ["id"]}, {"required": ["name"]}]})
    id: ResourceId | MISSING = MISSING
    name: ProfileName | MISSING = MISSING

    @model_validator(mode="after")
    def validate_read_target(self) -> Self:
        """Require exactly one of id or name."""
        if (self.id is MISSING) == (self.name is MISSING):
            validation_reason_code = "target_required" if self.id is MISSING else "target_exclusive"
            raise PydanticCustomError(
                validation_reason_code,
                "Provide exactly one of id or name",
                {"related_fields": ("id", "name")},
            )
        return self

    @property
    def equipment_target_value(self) -> int | str:
        """Return the selected equipment identifier or exact name."""
        if self.id is not MISSING:
            return self.id
        assert self.name is not MISSING
        return self.name


class EquipmentUpdateInput(EquipmentPatch, EquipmentWriteTarget):
    """Apply a declared equipment patch to one integer identifier."""

    pass


class SetupUpdateInput(SetupPatchSelection, EquipmentWriteTarget):
    """Apply a declared setup patch to one integer identifier."""

    pass


class EquipmentUsageQueryInput(EquipmentUsageInput, EquipmentReadTarget):
    """Request equipment usage for one read target."""

    pass


class SetupUsageQueryInput(SetupUsageInput, EquipmentReadTarget):
    """Request setup usage for one read target."""

    pass


class ResourceDeleteInput(DeleteInput, EquipmentWriteTarget):
    """Delete one explicitly confirmed equipment or setup record."""

    pass
