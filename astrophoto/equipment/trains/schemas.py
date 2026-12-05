"""Optical train inputs, member projections and list responses."""

from typing import Annotated, Literal

from pydantic import AfterValidator, Field, MISSING
from pydantic_core import PydanticCustomError

from ...api.contract import CanonicalId, InputModel, OutputModel
from ..devices.schemas import DeviceRecord
from ..schemas import ListQuery, Name, Notes


def _distinct_members(ids: list[str]) -> list[str]:
    if len(set(ids)) != len(ids):
        raise PydanticCustomError("duplicate", "A member may be selected only once")
    return ids


MemberIds = Annotated[
    list[CanonicalId], Field(max_length=50, json_schema_extra={"uniqueItems": True}), AfterValidator(_distinct_members)
]
MemberNames = Annotated[list[Name], Field(max_length=50)]


class TrainQuery(ListQuery):
    status: Literal["draft", "published", "archived"] | None = None


class MemberNamesInput(InputModel):
    camera_name: Name | None | MISSING = MISSING
    primary_optics_name: Name | None | MISSING = MISSING
    accessory_name: Name | None | MISSING = MISSING
    filter_names: MemberNames | MISSING = MISSING
    other_names: MemberNames | MISSING = MISSING


class CreateTrain(MemberNamesInput):
    name: Name
    notes: Notes | None = None
    camera_id: CanonicalId | None = None
    primary_optics_id: CanonicalId | None = None
    accessory_id: CanonicalId | None = None
    filter_ids: MemberIds = Field(default_factory=list)
    other_ids: MemberIds = Field(default_factory=list)


class PatchTrain(MemberNamesInput):
    name: Name | MISSING = MISSING
    notes: Notes | None | MISSING = MISSING
    camera_id: CanonicalId | None | MISSING = MISSING
    primary_optics_id: CanonicalId | None | MISSING = MISSING
    accessory_id: CanonicalId | None | MISSING = MISSING
    filter_ids: MemberIds | MISSING = MISSING
    other_ids: MemberIds | MISSING = MISSING


class TrainSummary(OutputModel):
    camera: str | None
    primary_optics: str | None
    accessories: list[str]
    filters: list[str]
    others: list[str]


class TrainRecord(OutputModel):
    id: CanonicalId
    name: str
    notes: str | None
    camera_id: CanonicalId | None
    primary_optics_id: CanonicalId | None
    accessory_id: CanonicalId | None
    filter_ids: list[CanonicalId]
    other_ids: list[CanonicalId]
    archived_at_utc: str | None
    row_version: int
    created_at_utc: str
    updated_at_utc: str
    deleted_at_utc: str | None
    status: Literal["draft", "published", "archived", "deleted"]
    summary: TrainSummary


class TrainDetail(TrainRecord):
    components: list[DeviceRecord]


class TrainPage(OutputModel):
    items: list[TrainRecord]
    total: int
    next: str | None


class UpdateTrainByName(InputModel):
    name: Name
    changes: PatchTrain


class TrainUpdateResult(OutputModel):
    before: TrainDetail
    after: TrainDetail
    changed: list[str]
    cleared: list[str]
