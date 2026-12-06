"""Equipment and equipment-group contracts of the public API."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, model_validator

from ..contracts import CanonicalID, HTTPModel, Nonempty

Version = Annotated[StrictInt, Field(ge=1)]
Kind = Literal["camera", "primary_optics", "optical_accessory", "filter", "other"]


class TechnicalFields(BaseModel):
    """Optional equipment specifications; null clears a field on update."""
    model_config = ConfigDict(extra='forbid')
    sensor_model: str | None = None
    pixel_size_um: float | None = None
    sensor_width_mm: float | None = None
    sensor_height_mm: float | None = None
    resolution_width_px: int | None = None
    resolution_height_px: int | None = None
    sensor_color: Literal['color', 'mono'] | None = None
    aperture_mm: float | None = None
    focal_length_mm: float | None = None
    accessory_type: str | None = None
    magnification: float | None = None
    back_focus_mm: float | None = None
    filter_type: str | None = None
    center_wavelength_nm: float | None = None
    bandwidth_nm: float | None = None
    filter_size: str | None = None


TECHNICAL_FIELDS = tuple(TechnicalFields.model_fields)


class EquipmentRecord(HTTPModel):
    id: CanonicalID
    equipment_type: Kind
    name: StrictStr
    product_name: StrictStr
    row_version: Version


class EquipmentUsage(HTTPModel):
    train_id: CanonicalID
    name: Nonempty


class EquipmentDetail(EquipmentRecord):
    usage_summary: list[EquipmentUsage]


class Preset(HTTPModel):
    id: CanonicalID
    camera_id: CanonicalID
    exposure_seconds: float | None
    iso: float | None
    gain: float | None
    offset: float | None
    binning: StrictStr | None
    readout_mode: StrictStr | None
    temperature_c: float | None
    created_at_utc: StrictStr


class PresetResult(HTTPModel):
    preset: Preset
    created: StrictBool


class EquipmentUpdateResult(HTTPModel):
    before: EquipmentDetail
    after: EquipmentDetail
    changed: list[StrictStr]
    cleared: list[StrictStr]


class TrainSummary(HTTPModel):
    camera: StrictStr | None
    primary_optics: StrictStr | None
    accessories: list[StrictStr]
    filters: list[StrictStr]
    others: list[StrictStr]


class TrainRecord(HTTPModel):
    id: CanonicalID
    name: StrictStr
    status: Literal["draft", "published", "archived", "deleted"]
    row_version: Version
    camera_id: CanonicalID | None
    primary_optics_id: CanonicalID | None
    accessory_id: CanonicalID | None
    filter_ids: Annotated[list[CanonicalID], Field(max_length=50)]
    other_ids: Annotated[list[CanonicalID], Field(max_length=50)]
    summary: TrainSummary

    @model_validator(mode="after")
    def consistent_members(self):
        summary = self.summary
        if (len(set(self.filter_ids)) != len(self.filter_ids) or len(set(self.other_ids)) != len(self.other_ids)
                or (summary.camera is None) != (self.camera_id is None)
                or (summary.primary_optics is None) != (self.primary_optics_id is None)
                or len(summary.accessories) != int(self.accessory_id is not None)
                or len(summary.filters) != len(self.filter_ids)
                or len(summary.others) != len(self.other_ids)):
            raise ValueError("train summary does not match member identifiers")
        return self


class TrainUpdateResult(HTTPModel):
    before: TrainRecord
    after: TrainRecord
    changed: list[StrictStr]
    cleared: list[StrictStr]


class ImpactTrain(HTTPModel):
    id: CanonicalID
    name: StrictStr
    row_version: Version


class ImpactAsset(HTTPModel):
    id: CanonicalID
    kind: StrictStr
    name: StrictStr
    revision: Version


class ImpactAttribute(HTTPModel):
    asset_id: CanonicalID
    revision: Version


class ImpactReferences(HTTPModel):
    trains: list[ImpactTrain]
    assets: list[ImpactAsset]
    attributes: list[ImpactAttribute]
    presets: list[Preset]


class Impact[T: HTTPModel](HTTPModel):
    target: T
    references: ImpactReferences
    token: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]


class Records[T: HTTPModel](HTTPModel):
    items: list[T]


class Page[T: HTTPModel](Records[T]):
    total: Annotated[StrictInt, Field(ge=0)]
    next: Annotated[StrictStr, Field(min_length=1, max_length=4096)] | None

    @model_validator(mode="after")
    def count_items(self):
        if self.total < len(self.items):
            raise ValueError("page total is less than returned records")
        return self
