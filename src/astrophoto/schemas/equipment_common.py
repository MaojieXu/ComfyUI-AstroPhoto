"""Shared equipment and setup fields, page contracts and deletion receipts."""

from typing import Annotated, Literal, Self

from pydantic import MISSING, AfterValidator, Field, NonNegativeInt, PositiveInt, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from ..core.constants import DEFAULT_PAGE_ITEM_COUNT, MAX_PAGE_ITEM_COUNT
from ..domain.equipment import EquipmentSortField, ProfileStatusKind
from .schema_models import InputModel, OutputModel, ResourceId, SortDirection


def _validate_single_line_text(declared_text_value: str) -> str:
    """Require one line of text without embedded line breaks.

    Args:
        declared_text_value: Text value supplied to the schema field.
    """
    if len(declared_text_value.splitlines()) != 1:
        raise ValueError("Expected a single line")
    return declared_text_value


ProfileName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128), AfterValidator(_validate_single_line_text)]
ProductName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256), AfterValidator(_validate_single_line_text)]
Notes = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None,
    AfterValidator(lambda declared_optional_text: declared_optional_text or None),
]
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=256)]
OpaqueToken = Annotated[str, Field(pattern=r"\S")]
UtcTimestamp = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z$")]
RowVersion = PositiveInt
Relation = Literal["equipment_setup"]
UsageCounts = dict[Literal["equipment_setup", "asset"], NonNegativeInt]
DeletionBlocker = Literal["equipment_setup", "asset"]


class PageInput(InputModel):
    """Accept cursor-based pagination parameters."""

    after: OpaqueToken | MISSING = MISSING
    limit: int = Field(default=DEFAULT_PAGE_ITEM_COUNT, ge=1, le=MAX_PAGE_ITEM_COUNT)


class ListInput(PageInput):
    """Accept shared equipment-list search and ordering parameters."""

    q: SearchText = ""
    exact_name: ProfileName | MISSING = MISSING
    status: ProfileStatusKind | Literal["all"] = "active"
    sort: EquipmentSortField = "created"
    direction: SortDirection = "desc"

    @model_validator(mode="after")
    def validate_exclusive_search(self) -> Self:
        """Reject simultaneous substring and exact-name filters."""
        if self.q and self.exact_name is not MISSING:
            raise PydanticCustomError("search_exclusive", "Choose q or exact_name", {"related_fields": ("q", "exact_name")})
        return self


class EquipmentUsageInput(PageInput):
    """Accept pagination for one equipment relationship kind."""

    relation: Relation | MISSING = MISSING


class Page[T: OutputModel](OutputModel):
    """Return one cursor-paginated page of public output items."""

    items: list[T]
    total: NonNegativeInt
    next_cursor: OpaqueToken | None


class NamedProfile(OutputModel):
    """Identify a named profile by stable ID and display name."""

    id: ResourceId
    name: ProfileName


class ProfileSummary(NamedProfile):
    """Summarize a profile together with status and revision."""

    status: ProfileStatusKind
    row_version: RowVersion


class ProfileDetails(OutputModel):
    """Expose profile notes, timestamps, and capture-reference state."""

    notes: Notes
    created_at_utc: UtcTimestamp
    updated_at_utc: UtcTimestamp
    has_capture_references: bool


class UsageItem(OutputModel):
    """Describe one resource that references an equipment profile."""

    id: ResourceId
    name: Annotated[str, StringConstraints(min_length=1, max_length=256)]
    relation: Literal["equipment_setup", "asset"]


class UsagePage(OutputModel):
    """Return grouped usage counts and one page of usage items."""

    counts: UsageCounts
    items: list[UsageItem]
    next_cursor: OpaqueToken | None


class DeleteInput(InputModel):
    """Confirm deletion of one versioned equipment resource."""

    expected_version: RowVersion
    confirmation: OpaqueToken


class DeletedResource(OutputModel):
    """Identify one successfully deleted resource."""

    id: ResourceId


class DeletionImpact(OutputModel):
    """Report deletion blockers, usage counts, and confirmation state."""

    id: ResourceId
    row_version: RowVersion
    allowed: bool
    blockers: list[DeletionBlocker]
    counts: UsageCounts
    confirmation: OpaqueToken | MISSING = MISSING

    @model_validator(mode="after")
    def validate_deletion_confirmation(self) -> Self:
        """Require confirmation exactly when deletion is allowed."""
        if self.allowed != (self.confirmation is not MISSING) or self.allowed == bool(self.blockers):
            raise ValueError("Deletion eligibility, blockers and confirmation disagree")
        return self
