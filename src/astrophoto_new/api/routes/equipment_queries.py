"""HTTP query strings use decimal limits. MCP keeps the strict integer contract."""

from pydantic import field_validator

from ...schemas.common import QueryModel
from ...schemas.equipment import EquipmentListInput
from ...schemas.equipment_common import EquipmentUsageInput
from ...schemas.equipment_setup import SetupListInput, SetupUsageInput


class _HttpPage(QueryModel):
    @field_validator("limit", mode="before", check_fields=False)
    @classmethod
    def decimal_limit(cls, value: object) -> int:
        if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
            raise ValueError("Expected a decimal page size")
        return int(value)


class EquipmentListQuery(_HttpPage, EquipmentListInput):
    pass


class SetupListQuery(_HttpPage, SetupListInput):
    pass


class EquipmentUsageQuery(_HttpPage, EquipmentUsageInput):
    pass


class SetupUsageQuery(_HttpPage, SetupUsageInput):
    pass
