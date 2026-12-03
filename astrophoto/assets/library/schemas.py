"""Public request and response types for registered files and their metadata."""

import math
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator, BeforeValidator, ConfigDict, Field, StrictFloat, StrictInt,
    StringConstraints, create_model, field_validator, model_validator,
)

from ...api.contract import CanonicalId, InputModel, OutputModel, QueryModel
from ..pagination import PageLimit


def _finite_number(value):
    try:
        if type(value) in (int, float) and math.isfinite(value):
            return value
    except OverflowError:
        pass
    raise ValueError("a finite number is required")


def _timestamp(value):
    datetime.fromisoformat(value)
    return value


def _distinct(values):
    if len(set(values)) != len(values):
        raise ValueError("equipment IDs must be distinct")
    return values


Number = Annotated[StrictInt | StrictFloat, BeforeValidator(_finite_number)]
NonNegative = Annotated[Number, Field(ge=0)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
EquipmentIds = Annotated[list[CanonicalId], Field(max_length=1000), AfterValidator(_distinct)]


class AssetProperties(InputModel):
    file_kind: Literal["image", "video", "other", "unknown"] | None = None
    usage: Literal["light", "dark", "flat", "bias", "dark_flat", "other", "unknown"] | None = None
    role: Literal["raw", "calibration_master", "master_frame", "processed"] | None = None
    calibration_method: Literal["bias", "dark_flat"] | None = None
    calibration_state: Literal["uncalibrated", "calibrated", "unknown", "not_applicable"] | None = None
    stage: Literal["raw", "preprocessed", "registered", "stacked", "mosaiced", "postprocessed", "finished", "unknown"] | None = None
    camera_id: CanonicalId | None = None
    optical_train_id: CanonicalId | None = None
    source_asset_id: CanonicalId | None = None
    source_collection_id: CanonicalId | None = None
    calibration_source_asset_id: CanonicalId | None = None
    equipment_ids: EquipmentIds | None = None
    exposure: NonNegative | None = None
    iso: NonNegative | None = None
    gain: Number | None = None
    offset: Number | None = None
    temperature: Number | None = None
    fwhm: NonNegative | None = None
    snr: NonNegative | None = None
    order: Number | None = None
    target: Text | None = None
    target_type: Text | None = None
    captured_at: Annotated[Text, AfterValidator(_timestamp)] | None = None
    notes: Notes | None = None
    filter: Text | None = None
    band: Text | None = None
    binning: Text | None = None
    panel: Text | None = None
    channel: Text | None = None
    region: Text | None = None
    batch: Text | None = None
    workflow: Text | None = None
    node: Text | None = None
    readout_mode: Text | None = None


class StoredProperties(AssetProperties):
    """Typed imports also record the master purpose selected in the catalog."""

    model_config = ConfigDict(extra="allow")
    master_type: str | None = None
    # Collected outputs can inherit these identifiers directly from producer provenance.
    node: str | None = None
    workflow: str | None = None


class CollectOutput(InputModel):
    output_id: CanonicalId
    attributes: AssetProperties = Field(default_factory=AssetProperties)


class EditFile(InputModel):
    attributes: AssetProperties


class GroupQuery(QueryModel):
    limit: PageLimit = 100
    after: CanonicalId | Literal[""] | None = None


def _split_ids(value):
    if not isinstance(value, str):
        raise ValueError("expected comma-separated asset IDs")
    return value.split(",") if value else []


CsvAssetIds = Annotated[list[CanonicalId], Field(max_length=100), BeforeValidator(_split_ids, json_schema_input_type=str)]


class _FileSearch(GroupQuery):
    q: str = ""
    asset_ids: CsvAssetIds | None = None
    import_group_id: CanonicalId | Literal["ungrouped", ""] | None = None
    workspace_id: str | None = None
    extension: str | None = None
    exclude_calibration: str | None = None
    available: Literal["true", "false"] | None = None
    sort: str | None = None

    def search_parameters(self):
        values = self.model_dump(exclude_unset=True)
        values["attributes"] = {key: values.pop(key) for key in AssetProperties.model_fields.keys() & values.keys()}
        return values

    @model_validator(mode="before")
    @classmethod
    def reject_obsolete_scopes(cls, values):
        if isinstance(values, dict) and values.keys() & {"project_id", "folder_id", "collection_id", "session_id"}:
            raise ValueError("invalid search scope")
        return values

    @field_validator("sort")
    @classmethod
    def check_sort(cls, value):
        allowed = (AssetProperties.model_fields.keys() - {"equipment_ids"}) | {"id", "name", "size_bytes", "mtime_ns", "import_index"}
        if value is not None and value.removeprefix("-") not in allowed:
            raise ValueError("unknown asset sort")
        return value


# All file properties are searchable. Numeric filters additionally accept "unknown" for missing values.
_numeric_fields = {"exposure", "iso", "gain", "offset", "temperature", "fwhm", "snr", "order"}
_numeric_filter = Annotated[float, Field(allow_inf_nan=False)] | Literal["unknown"] | None
AssetListQuery = create_model(
    "AssetListQuery", __base__=_FileSearch,
    **{key: (_numeric_filter if key in _numeric_fields else str | None, None) for key in AssetProperties.model_fields},
)


class AssetRecord(OutputModel):
    id: CanonicalId
    name: str
    size_bytes: int
    mtime_ns: str
    revision: int
    attributes: StoredProperties
    catalog_resource: Literal["video", "image_result", "calibration_master"] | None = None
    workspace_id: CanonicalId
    import_group_id: CanonicalId | None
    import_index: int | None
    available: bool
    reason: str | None


class AssetPage(OutputModel):
    items: list[AssetRecord]
    next: CanonicalId | None


class GroupWorkspace(OutputModel):
    id: CanonicalId
    name: str
    count: int


class ImportGroup(OutputModel):
    id: CanonicalId
    revision: int
    name: str
    frame_type: str
    count: int
    workspaces: list[GroupWorkspace]
    available: bool | None


class ImportGroupPage(OutputModel):
    items: list[ImportGroup]
    next: CanonicalId | None
