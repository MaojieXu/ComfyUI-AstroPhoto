"""Single-device HTTP inputs and projections."""

from pydantic import Field, MISSING, model_validator

from ...api.contract import CanonicalId, InputModel, OutputModel
from ..schemas import EquipmentKind, ListQuery, Name, Notes


class DeviceQuery(ListQuery):
    kind: EquipmentKind | None = Field(default=None, alias="type")


class CreateDevice(InputModel):
    equipment_type: EquipmentKind
    name: Name
    product_name: Name
    notes: Notes | None = None


class PatchDevice(InputModel):
    name: Name | MISSING = MISSING
    product_name: Name | MISSING = MISSING
    notes: Notes | None | MISSING = MISSING

    @model_validator(mode="after")
    def require_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one device field is required")
        return self


class DeviceRecord(OutputModel):
    id: CanonicalId
    equipment_type: EquipmentKind
    name: str
    product_name: str
    notes: str | None
    archived_at_utc: str | None
    row_version: int
    created_at_utc: str
    updated_at_utc: str


class TrainReference(OutputModel):
    train_id: CanonicalId
    name: str


class DeviceDetail(DeviceRecord):
    usage_summary: list[TrainReference]


class DevicePage(OutputModel):
    items: list[DeviceRecord]
    total: int
    next: str | None
