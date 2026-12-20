"""Optical train inputs, member projections and list responses."""

from typing import Annotated

from pydantic import AfterValidator, Field, MISSING, model_validator
from pydantic_core import PydanticCustomError

from ...api.contract import CanonicalId, ExpectedRevision, InputModel, OutputModel
from ..devices.schemas import DeviceRecord
from ..schemas import EquipmentPage, ListQuery, Name, Notes


def _distinct_members(ids: list[str]) -> list[str]:
    if len(set(ids)) != len(ids):
        raise PydanticCustomError("duplicate", "A member may be selected only once")
    return ids


MemberIds = Annotated[
    list[CanonicalId], Field(max_length=50, json_schema_extra={"uniqueItems": True}), AfterValidator(_distinct_members)
]
MemberNames = Annotated[list[Name], Field(max_length=50)]


class TrainQuery(ListQuery):
    pass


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
    expected_version: ExpectedRevision | MISSING = MISSING
    name: Name | MISSING = MISSING
    notes: Notes | None | MISSING = MISSING
    camera_id: CanonicalId | None | MISSING = MISSING
    primary_optics_id: CanonicalId | None | MISSING = MISSING
    accessory_id: CanonicalId | None | MISSING = MISSING
    filter_ids: MemberIds | MISSING = MISSING
    other_ids: MemberIds | MISSING = MISSING


    @model_validator(mode="after")
    def require_update(self):
        if not self.model_fields_set - {"expected_version"}:
            raise ValueError("At least one group field is required")
        return self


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
    filter_ids: MemberIds
    other_ids: MemberIds
    row_version: int
    created_at_utc: str
    updated_at_utc: str
    summary: TrainSummary

    @model_validator(mode="after")
    def validate_summary(self):
        summary = self.summary
        if ((self.camera_id is None) != (summary.camera is None)
                or (self.primary_optics_id is None) != (summary.primary_optics is None)
                or len(summary.accessories) != int(self.accessory_id is not None)
                or len(summary.filters) != len(self.filter_ids)
                or len(summary.others) != len(self.other_ids)):
            raise ValueError("Train members disagree with summary")
        return self


class TrainDetail(TrainRecord):
    has_capture_references: bool = False
    components: list[DeviceRecord]


class TrainPage(EquipmentPage):
    items: list[TrainRecord]


class UpdateTrainByName(InputModel):
    name: Name
    changes: PatchTrain


class TrainUpdateResult(OutputModel):
    before: TrainDetail
    after: TrainDetail
    changed: list[str]
    cleared: list[str]
