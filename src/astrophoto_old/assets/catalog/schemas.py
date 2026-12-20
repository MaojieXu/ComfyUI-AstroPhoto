from __future__ import annotations

"""Wire formats for catalog resources, subframes and calibration bindings."""

from typing import Annotated, Literal

from pydantic import (
    MISSING, AfterValidator, BeforeValidator, Field, FiniteFloat, StrictBool, StringConstraints,
    ValidationInfo, WrapValidator, model_validator,
)

from ...api.contract import CanonicalId, ExpectedRevision, HostPath, IdPath, InputModel, OutputModel, QueryModel
from ..library.schemas import AssetRecord, NonNegative, Notes, Number, Text
from ..pagination import PageLimit, SortOrder
from .rules import name_key


Resource = Literal["subframe_collection", "video", "image_result", "calibration_master"]
FrameType = Literal["light", "dark", "flat", "bias", "dark_flat", "unknown"]
CalibrationState = Literal["unknown", "calibrated", "uncalibrated"]
FilterState = Literal["unknown", "none", "selected"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class ResourcePath(IdPath):
    resource: Resource


class ListingPath(InputModel):
    resource: Resource | Literal["assets"]


class MemberPath(IdPath):
    file_id: CanonicalId


class BindingPath(IdPath):
    master_id: CanonicalId


def _absent_if_blank(value):
    return None if value == "" else value


NumericFilter = Annotated[FiniteFloat | None, BeforeValidator(_absent_if_blank)]
CursorFilter = Annotated[CanonicalId | None, BeforeValidator(_absent_if_blank)]


class CatalogQuery(QueryModel):
    limit: PageLimit = 100
    after: CursorFilter = None
    q: str | None = None
    exact_name: str | None = None
    sort: SortOrder | None = None
    asset_type: Literal["subframe_collection", "video", "master_frame", "image_result", ""] | None = None
    collection: CursorFilter = None
    collection_name: str | None = None
    expected_collection_id: CursorFilter = None
    project_id: CursorFilter = None
    project_name: str | None = None
    unknown: str | None = None
    frame_type: str | None = None
    master_type: str | None = None
    calibration_state: str | None = None
    exposure_seconds: NumericFilter = None
    iso: NumericFilter = None
    gain: NumericFilter = None
    offset: NumericFilter = None
    temperature_c: NumericFilter = None
    binning: str | None = None
    readout_mode: str | None = None
    equipment: str | None = None
    filter: str | None = None
    camera: str | None = None
    camera_id: CursorFilter = None

    @model_validator(mode="before")
    @classmethod
    def reject_obsolete_filters(cls, values):
        if "type" in values or "result_type" in values:
            raise ValueError("Select catalog records with asset_type")
        if values.get("project_id") and values.get("project_name"):
            raise ValueError("Choose project_id or project_name")
        allowed = {"frame_type", "master_type", "calibration_state", "exposure_seconds", "iso", "gain", "offset",
                   "temperature_c", "binning", "readout_mode", "equipment", "filter", "camera"}
        if values.get("unknown") and any(part not in allowed for part in values["unknown"].split(",")):
            raise ValueError("Unknown filter field")
        return values


class DetailQuery(QueryModel):
    summary: str | None = None
    bindings: str | None = None


class DirectoryQuery(QueryModel):
    limit: PageLimit | None = None
    after: str | None = None


class DirectoryRequest(InputModel):
    path: HostPath


class CandidateQuery(QueryModel):
    after: CursorFilter = None
    limit: PageLimit = 100


class MembersQuery(QueryModel):
    after: CursorFilter = None
    limit: PageLimit = 50
    view: str | None = None


class CaptureFields(InputModel):
    exposure_seconds: NonNegative | None = None
    iso: NonNegative | None = None
    gain: Number | None = None
    offset: Number | None = None
    temperature_c: Number | None = None
    binning: Text | None = None
    readout_mode: Text | None = None


class OpticalSelection(InputModel):
    equipment_train_id: CanonicalId | None | MISSING = MISSING
    equipment_group: Name | None | MISSING = MISSING
    filter_state: FilterState | MISSING = MISSING
    filter_id: CanonicalId | None | MISSING = MISSING
    filter_name: Name | None | MISSING = MISSING


class EditLink(OutputModel):
    collection: str
    name: str
    reason: str | None = None


class EditImpact(OutputModel):
    id: CanonicalId
    name: str
    keep: list[EditLink]
    detach: list[EditLink]
    attach: list[EditLink]
    confirmation_token: str


class VideoPatch(OpticalSelection):
    """Fields accepted for a video."""

    confirmation_token: str | MISSING = MISSING

    revision: ExpectedRevision | MISSING = MISSING
    name: Name | MISSING = MISSING
    notes: Notes | None = None


def _unique_ids(values):
    if len(set(values)) != len(values):
        raise ValueError("Master IDs must be unique")
    return values


MasterIds = Annotated[
    list[CanonicalId], Field(max_length=1000, json_schema_extra={"uniqueItems": True}), AfterValidator(_unique_ids),
]


def _unique_names(values):
    if len({name_key(value) for value in values}) != len(values):
        raise ValueError("Names must be unique")
    return values


Names = Annotated[list[Name], Field(min_length=1, max_length=1000), AfterValidator(_unique_names)]


class CollectionPatch(VideoPatch, CaptureFields):
    """Fields accepted for a subframe collection."""

    camera: Name | None | MISSING = MISSING
    camera_id: CanonicalId | None | MISSING = MISSING
    master_ids: MasterIds | MISSING = MISSING
    master_names: Names | MISSING = MISSING
    frame_type: FrameType | MISSING = MISSING
    calibration_state: CalibrationState | MISSING = MISSING


class ImagePatch(VideoPatch, CaptureFields):
    """Fields accepted for an image result or calibration master."""

    camera: Name | None | MISSING = MISSING
    master_type: FrameType | None = None
    camera_id: CanonicalId | None = None


PATCH_MODELS = {
    "video": VideoPatch,
    "subframe_collection": CollectionPatch,
    "image_result": ImagePatch,
    "calibration_master": ImagePatch,
}


def _select_patch(value, handler, info: ValidationInfo):
    path = (info.context or {}).get("path")
    if path is None:
        return handler(value)
    return PATCH_MODELS[path.resource].model_validate(value, context=info.context)


ResourcePatch = Annotated[CollectionPatch | ImagePatch | VideoPatch, WrapValidator(_select_patch)]


class CalibrationCandidates(OpticalSelection, CaptureFields):
    frame_type: FrameType = "unknown"
    camera_id: CanonicalId | None = None
    camera: Name | None = None
    selected_master_ids: MasterIds = Field(default_factory=list)
    selected_master_names: Names | None = None

    @model_validator(mode="after")
    def one_master_selector(self):
        if self.selected_master_names is not None and "selected_master_ids" in self.model_fields_set:
            raise ValueError("Provide only one selected master selector")
        return self


class BindMasters(InputModel):
    master_ids: MasterIds
    preview: StrictBool = False
    confirmation_token: str | None = None


class NamedBinding(InputModel):
    collection_name: Name
    master_names: Names
    preview: StrictBool = False
    confirmation_token: str | None = None


class BatchBinding(InputModel):
    collection_ids: MasterIds | None = None
    collection_names: Names | None = None
    master_id: CanonicalId | None = None
    master_name: Name | None = None
    action: Literal["bind", "unbind"]
    preview: StrictBool = False
    confirmation_tokens: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def one_selector(self):
        if (self.collection_ids is None) == (self.collection_names is None) or self.collection_ids == []:
            raise ValueError("Provide exactly one nonempty collection selector")
        if (self.master_id is None) == (self.master_name is None):
            raise ValueError("Provide exactly one master selector")
        return self


class BatchBindingItem(OutputModel):
    collection_id: CanonicalId | None = None
    collection_name: Name | None = None
    comparison: ComparisonItem | None = None
    bound: bool | None = None
    error: str | None = None
    stage: str | None = None
    reason_code: str | None = None
    confirmation_token: str | None = None


class BatchBindingResult(OutputModel):
    items: list[BatchBindingItem]


class ComparisonField(OutputModel):
    status: Literal["match", "difference", "unknown"]
    actual: str | float | int | None
    expected: str | float | int | None


class ComparisonItem(OutputModel):
    id: CanonicalId
    name: str
    fields: dict[str, ComparisonField]
    previous_master_id: str | None = None
    previous_master_name: str | None = None
    bias_exposure_seconds: float | None = None
    warnings: list[str] = Field(default_factory=list)


class Comparisons(OutputModel):
    items: list[ComparisonItem]
    confirmation_token: str
    collection_id: CanonicalId | None = None


class NamedFiles(OutputModel):
    names: list[str]


class FileNamePage(OutputModel):
    items: list[str]
    total: int
    next: str | None


class FileLocation(OutputModel):
    workspace_id: str
    relative_path: str
    file_path: str | None


class SubframeFile(FileLocation):
    id: CanonicalId
    collection_id: CanonicalId
    file_name: str
    size_bytes: int


class MemberPage(OutputModel):
    items: list[SubframeFile | AssetRecord]
    total: int
    next: str | None
    collection_name: str


class DeviceSnapshot(OutputModel):
    id: str
    equipment_type: str
    name: str
    product_name: str
    notes: str | None = None
    sensor_model: str | None = None
    pixel_size_um: float | None = None
    sensor_width_mm: float | None = None
    sensor_height_mm: float | None = None
    resolution_width_px: int | None = None
    resolution_height_px: int | None = None
    sensor_color: str | None = None
    aperture_mm: float | None = None
    focal_length_mm: float | None = None
    accessory_type: str | None = None
    magnification: float | None = None
    back_focus_mm: float | None = None
    filter_type: str | None = None
    center_wavelength_nm: float | None = None
    bandwidth_nm: float | None = None
    filter_size: str | None = None
    row_version: int
    created_at_utc: str
    updated_at_utc: str


class OpticalSnapshot(OutputModel):
    id: str
    name: str
    camera_id: str | None
    components: list[DeviceSnapshot]
    primary_optics_id: str | None = None
    accessory_id: str | None = None
    filter_ids: list[str] = Field(default_factory=list)
    other_ids: list[str] = Field(default_factory=list)
    notes: str | None = None
    deleted_at_utc: str | None = None
    row_version: int
    created_at_utc: str
    updated_at_utc: str


class CatalogEntry(OutputModel):
    id: CanonicalId
    name: str
    notes: str | None
    revision: int
    created_at_utc: str
    updated_at_utc: str
    equipment_train_id: str | None
    filter_id: str | None
    filter_state: FilterState
    equipment_snapshot: OpticalSnapshot | None
    filter_snapshot: DeviceSnapshot | None
    extensions: list[str]
    workspace_ids: list[str]


class RecordedCapture(OutputModel):
    exposure_seconds: float | None
    iso: float | None
    gain: float | None
    offset: float | None
    temperature_c: float | None
    binning: str | None
    readout_mode: str | None


class CollectionRecord(CatalogEntry, RecordedCapture):
    asset_type: Literal["subframe_collection"]
    camera_id: str | None = None
    camera_snapshot: DeviceSnapshot | None = None
    frame_type: FrameType
    calibration_state: CalibrationState
    count: int
    subframes: list[SubframeFile] = Field(default_factory=list)
    master_ids: list[str] = Field(default_factory=list)


class FileRecord(CatalogEntry, FileLocation):
    file_name: str | None


class VideoRecord(FileRecord):
    asset_type: Literal["video"]


class ImageRecord(FileRecord, RecordedCapture):
    asset_type: Literal["image_result"]
    master_type: None
    camera_id: str | None = None
    camera_snapshot: DeviceSnapshot | None = None


class MasterRecord(FileRecord, RecordedCapture):
    asset_type: Literal["master_frame"]
    master_type: FrameType
    camera_id: str | None = None
    camera_snapshot: DeviceSnapshot | None = None
    warnings: list[str] = Field(default_factory=list)
    comparison: dict[str, ComparisonField] | None = None
    status: Literal["match", "difference", "unknown"] | None = None


CatalogResource = Annotated[CollectionRecord | VideoRecord | ImageRecord | MasterRecord, Field(discriminator="asset_type")]


class CatalogPage(OutputModel):
    empty_reason: str | None = None
    collection_id: CanonicalId | None = None
    items: list[CatalogResource]
    next: str | None
    total: int


class MasterList(OutputModel):
    items: list[MasterRecord]


class Unlinked(OutputModel):
    deleted: Literal[True]
