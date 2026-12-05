"""Single-device HTTP inputs and projections."""

from typing import Annotated, Literal

from pydantic import Field, FiniteFloat, MISSING, model_validator

from ...api.contract import CanonicalId, InputModel, OutputModel
from ..schemas import EquipmentKind, ListQuery, Name, Notes


class DeviceQuery(ListQuery):
    kind: EquipmentKind | None = Field(default=None, alias="type")


Positive = Annotated[FiniteFloat, Field(gt=0)]
PositiveInt = Annotated[int, Field(gt=0)]
DeviceText = Annotated[str, Field(min_length=1, max_length=120)]


class CreateDevice(InputModel):
    equipment_type: EquipmentKind
    name: Name
    product_name: Name
    notes: Notes | None = None
    sensor_model: DeviceText | None = None
    pixel_size_um: Positive | None = None
    sensor_width_mm: Positive | None = None
    sensor_height_mm: Positive | None = None
    resolution_width_px: PositiveInt | None = None
    resolution_height_px: PositiveInt | None = None
    sensor_color: Literal["color", "mono"] | None = None
    aperture_mm: Positive | None = None
    focal_length_mm: Positive | None = None
    accessory_type: DeviceText | None = None
    magnification: Positive | None = None
    back_focus_mm: Positive | None = None
    filter_type: DeviceText | None = None
    center_wavelength_nm: Positive | None = None
    bandwidth_nm: Positive | None = None
    filter_size: DeviceText | None = None


class PatchDevice(InputModel):
    name: Name | MISSING = MISSING
    product_name: Name | MISSING = MISSING
    notes: Notes | None | MISSING = MISSING
    sensor_model: DeviceText | None | MISSING = MISSING
    pixel_size_um: Positive | None | MISSING = MISSING
    sensor_width_mm: Positive | None | MISSING = MISSING
    sensor_height_mm: Positive | None | MISSING = MISSING
    resolution_width_px: PositiveInt | None | MISSING = MISSING
    resolution_height_px: PositiveInt | None | MISSING = MISSING
    sensor_color: Literal["color", "mono"] | None | MISSING = MISSING
    aperture_mm: Positive | None | MISSING = MISSING
    focal_length_mm: Positive | None | MISSING = MISSING
    accessory_type: DeviceText | None | MISSING = MISSING
    magnification: Positive | None | MISSING = MISSING
    back_focus_mm: Positive | None | MISSING = MISSING
    filter_type: DeviceText | None | MISSING = MISSING
    center_wavelength_nm: Positive | None | MISSING = MISSING
    bandwidth_nm: Positive | None | MISSING = MISSING
    filter_size: DeviceText | None | MISSING = MISSING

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
    sensor_model: str | None
    pixel_size_um: float | None
    sensor_width_mm: float | None
    sensor_height_mm: float | None
    resolution_width_px: int | None
    resolution_height_px: int | None
    sensor_color: str | None
    aperture_mm: float | None
    focal_length_mm: float | None
    accessory_type: str | None
    magnification: float | None
    back_focus_mm: float | None
    filter_type: str | None
    center_wavelength_nm: float | None
    bandwidth_nm: float | None
    filter_size: str | None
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


from ...assets.library.schemas import NonNegative, Number, Text


class CaptureFields(InputModel):
    exposure_seconds: NonNegative | None = None
    iso: NonNegative | None = None
    gain: Number | None = None
    offset: Number | None = None
    binning: Text | None = None
    readout_mode: Text | None = None
    temperature_c: Number | None = None


class PresetPath(InputModel):
    id: CanonicalId
    preset_id: CanonicalId


class PresetRecord(CaptureFields, OutputModel):
    id: CanonicalId
    camera_id: CanonicalId
    created_at_utc: str


class PresetList(OutputModel):
    items: list[PresetRecord]


class PresetResult(OutputModel):
    preset: PresetRecord
    created: bool


class UpdateDeviceByName(InputModel):
    name: Name
    changes: PatchDevice


class DeviceUpdateResult(OutputModel):
    before: DeviceDetail
    after: DeviceDetail
    changed: list[str]
    cleared: list[str]
