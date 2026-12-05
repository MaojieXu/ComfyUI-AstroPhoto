"""Wire formats for catalog resources, subframes and calibration bindings."""

from typing import Annotated, Literal

from pydantic import (
    MISSING, AfterValidator, BeforeValidator, Field, FiniteFloat, StrictBool, StringConstraints,
    ValidationInfo, WrapValidator, model_validator,
)

from ...api.contract import CanonicalId, ExpectedRevision, HostPath, IdPath, InputModel, OutputModel, QueryModel
from ..library.schemas import AssetRecord, NonNegative, Notes, Number, Text
from ..pagination import PageLimit, SortOrder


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
    asset_type: Literal["master_frame", "image_result", ""] | None = None
    collection: CursorFilter = None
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

    @model_validator(mode="before")
    @classmethod
    def reject_obsolete_filters(cls, values):
        if "type" in values or "result_type" in values:
            raise ValueError("Select catalog records with asset_type")
        return values


class DetailQuery(QueryModel):
    summary: str | None = None
    bindings: str | None = None


class DirectoryQuery(QueryModel):
    limit: PageLimit | None = None
    after: str | None = None


class DirectoryRequest(InputModel):
    path: HostPath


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


class VideoPatch(OpticalSelection):
    """Fields accepted for a video."""

    revision: ExpectedRevision | MISSING = MISSING
    name: Name | MISSING = MISSING
    notes: Notes | None = None


class CollectionPatch(VideoPatch, CaptureFields):
    """Fields accepted for a subframe collection."""

    frame_type: FrameType | MISSING = MISSING
    calibration_state: CalibrationState | MISSING = MISSING


class ImagePatch(VideoPatch, CaptureFields):
    """Fields accepted for an image result or calibration master."""

    master_type: FrameType | None = None
    camera_id: CanonicalId | None = None
    source_collection_id: CanonicalId | None = None
    source_collection_name: Name | None | MISSING = MISSING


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


def _unique_ids(values):
    if len(set(values)) != len(values):
        raise ValueError("Master IDs must be unique")
    return values


MasterIds = Annotated[
    list[CanonicalId], Field(max_length=1000, json_schema_extra={"uniqueItems": True}), AfterValidator(_unique_ids),
]


class BindMasters(InputModel):
    master_ids: MasterIds
    preview: StrictBool = False


class ComparisonField(OutputModel):
    status: Literal["match", "difference", "unknown"]
    actual: str | float | int | None
    expected: str | float | int | None


class ComparisonItem(OutputModel):
    id: CanonicalId
    name: str
    fields: dict[str, ComparisonField]


class Comparisons(OutputModel):
    items: list[ComparisonItem]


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
    archived_at_utc: str | None = None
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
    archived_at_utc: str | None = None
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
    frame_type: FrameType
    calibration_state: CalibrationState
    count: int
    subframes: list[SubframeFile] = Field(default_factory=list)
    master_ids: list[str] = Field(default_factory=list)


class FileRecord(CatalogEntry, FileLocation):
    file_name: str | None


class VideoRecord(FileRecord):
    asset_type: Literal["video"]


class ImageRecord(FileRecord):
    asset_type: Literal["image_result"]
    master_type: None


class MasterRecord(FileRecord, RecordedCapture):
    asset_type: Literal["master_frame"]
    master_type: FrameType
    source_collection_id: str | None
    source_collection_name: str | None = None
    camera_id: str | None = None
    camera_snapshot: DeviceSnapshot | None = None
    comparison: dict[str, ComparisonField] | None = None
    status: Literal["match", "difference", "unknown"] | None = None


CatalogResource = Annotated[CollectionRecord | VideoRecord | ImageRecord | MasterRecord, Field(discriminator="asset_type")]


class CatalogPage(OutputModel):
    items: list[CatalogResource]
    next: str | None
    total: int


class MasterList(OutputModel):
    items: list[MasterRecord]


class Unlinked(OutputModel):
    deleted: Literal[True]
