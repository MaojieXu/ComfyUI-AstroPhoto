"""Flatten target IDs into MCP arguments without accepting them in HTTP bodies."""

from typing import Self

from pydantic import MISSING, ConfigDict, model_validator
from pydantic_core import PydanticCustomError

from ...schemas.common import InputModel, ResourceId
from ...schemas.equipment import EquipmentPatch
from ...schemas.equipment_common import DeleteInput, EquipmentUsageInput, ProfileName
from ...schemas.equipment_setup import SetupPatchSelection, SetupUsageInput


class WriteTarget(InputModel):
    id: ResourceId


class ReadTarget(InputModel):
    model_config = ConfigDict(json_schema_extra={"oneOf": [{"required": ["id"]}, {"required": ["name"]}]})
    id: ResourceId | MISSING = MISSING
    name: ProfileName | MISSING = MISSING

    @model_validator(mode="after")
    def require_one_target(self) -> Self:
        if (self.id is MISSING) == (self.name is MISSING):
            reason = "target_required" if self.id is MISSING else "target_exclusive"
            raise PydanticCustomError(reason, "Provide exactly one of id or name", {"related_fields": ("id", "name")})
        return self

    @property
    def target(self) -> int | str:
        if self.id is not MISSING:
            return self.id
        assert self.name is not MISSING
        return self.name


class EquipmentUpdateArguments(EquipmentPatch, WriteTarget):
    pass


class SetupUpdateArguments(SetupPatchSelection, WriteTarget):
    pass


class EquipmentUsageArguments(EquipmentUsageInput, ReadTarget):
    pass


class SetupUsageArguments(SetupUsageInput, ReadTarget):
    pass


class DeleteArguments(DeleteInput, WriteTarget):
    pass
