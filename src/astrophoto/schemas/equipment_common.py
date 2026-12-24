"""Shared equipment and setup fields, page contracts and deletion receipts."""

from typing import Annotated, Literal, Self

from pydantic import MISSING, AfterValidator, Field, NonNegativeInt, PositiveInt, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from ..core.constants import DEFAULT_PAGE_ITEM_COUNT, MAX_PAGE_ITEM_COUNT
from ..domain.equipment import EquipmentSort, ProfileStatus
from .common import InputModel, OutputModel, ResourceId, SortDirection


def _single_line(value: str) -> str:
    if len(value.splitlines()) != 1:
        raise ValueError("Expected a single line")
    return value


ProfileName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128), AfterValidator(_single_line)]
ProductName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256), AfterValidator(_single_line)]
Notes = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None, AfterValidator(lambda value: value or None)
]
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=256)]
OpaqueToken = Annotated[str, Field(pattern=r"\S")]
UtcTimestamp = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z$")]
RowVersion = PositiveInt
Relation = Literal["equipment_setup"]
UsageCounts = dict[Literal["equipment_setup", "asset"], NonNegativeInt]
DeletionBlocker = Literal["equipment_setup", "asset"]


class PageInput(InputModel):
    after: OpaqueToken | MISSING = MISSING
    limit: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT)


class ListInput(PageInput):
    q: SearchText = ""
    exact_name: ProfileName | MISSING = MISSING
    status: ProfileStatus | Literal["all"] = "active"
    sort: EquipmentSort = "created"
    direction: SortDirection = "desc"

    @model_validator(mode="after")
    def exclusive_search(self) -> Self:
        if self.q and self.exact_name is not MISSING:
            raise PydanticCustomError("search_exclusive", "Choose q or exact_name", {"related_fields": ("q", "exact_name")})
        return self


class EquipmentUsageInput(PageInput):
    relation: Relation | MISSING = MISSING


class Page[T: OutputModel](OutputModel):
    items: list[T]
    total: NonNegativeInt
    next_cursor: OpaqueToken | None


class NamedProfile(OutputModel):
    id: ResourceId
    name: ProfileName


class ProfileSummary(NamedProfile):
    status: ProfileStatus
    row_version: RowVersion


class ProfileDetails(OutputModel):
    notes: Notes
    created_at_utc: UtcTimestamp
    updated_at_utc: UtcTimestamp
    has_capture_references: bool


class UsageItem(OutputModel):
    id: ResourceId
    name: Annotated[str, StringConstraints(min_length=1, max_length=256)]
    relation: Literal["equipment_setup", "asset"]


class UsagePage(OutputModel):
    counts: UsageCounts
    items: list[UsageItem]
    next_cursor: OpaqueToken | None


class DeleteInput(InputModel):
    expected_version: RowVersion
    confirmation: OpaqueToken


class DeletedResource(OutputModel):
    id: ResourceId


class DeletionImpact(OutputModel):
    id: ResourceId
    row_version: RowVersion
    allowed: bool
    blockers: list[DeletionBlocker]
    counts: UsageCounts
    confirmation: OpaqueToken | MISSING = MISSING

    @model_validator(mode="after")
    def check_confirmation(self) -> Self:
        if self.allowed != (self.confirmation is not MISSING) or self.allowed == bool(self.blockers):
            raise ValueError("Deletion eligibility, blockers and confirmation disagree")
        return self
