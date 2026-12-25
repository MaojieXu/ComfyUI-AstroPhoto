"""Shared equipment and setup fields, page contracts and deletion receipts."""

from typing import Annotated, Literal, Self

from pydantic import MISSING, AfterValidator, Field, NonNegativeInt, PositiveInt, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from ..core.constants import DEFAULT_PAGE_ITEM_COUNT, MAX_PAGE_ITEM_COUNT
from ..domain.equipment import EquipmentSortField, ProfileStatusKind
from .schema_models import ProtocolInputModel, ProtocolOutputModel, ResourceIdentifierValue, SortDirectionValue


def _validate_single_line_text(declared_text_value: str) -> str:
    """Require one line of text without embedded line breaks.

    Args:
        declared_text_value: Text value supplied to the schema field.
    """
    if len(declared_text_value.splitlines()) != 1:
        raise ValueError("Expected a single line")
    return declared_text_value


type EquipmentProfileNameValue = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    AfterValidator(_validate_single_line_text),
]
type EquipmentProductNameValue = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=256),
    AfterValidator(_validate_single_line_text),
]
type EquipmentNotesValue = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None,
    AfterValidator(lambda declared_optional_text: declared_optional_text or None),
]
type EquipmentSearchTextValue = Annotated[str, StringConstraints(strip_whitespace=True, max_length=256)]
type OpaqueCursorTokenValue = Annotated[str, Field(pattern=r"\S")]
type UtcTimestampValue = Annotated[
    str,
    Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z$"),
]
type RecordRowVersionValue = PositiveInt
type UsageRelationKind = Literal["equipment_setup"]
type UsageCountsByRelationKind = dict[Literal["equipment_setup", "asset"], NonNegativeInt]
type DeletionBlockerKind = Literal["equipment_setup", "asset"]


class CursorPageInput(ProtocolInputModel):
    """Accept cursor-based pagination parameters."""

    after_page_cursor: OpaqueCursorTokenValue | MISSING = Field(default=MISSING, alias="after")
    maximum_item_count: int = Field(
        default=DEFAULT_PAGE_ITEM_COUNT,
        ge=1,
        le=MAX_PAGE_ITEM_COUNT,
        alias="limit",
    )


class EquipmentListQueryInput(CursorPageInput):
    """Accept shared equipment-list search and ordering parameters."""

    search_query_text: EquipmentSearchTextValue = Field(default="", alias="q")
    exact_profile_name: EquipmentProfileNameValue | MISSING = Field(default=MISSING, alias="exact_name")
    profile_status_filter: ProfileStatusKind | Literal["all"] = Field(default="active", alias="status")
    sort_field_name: EquipmentSortField = Field(default="created", alias="sort")
    sort_direction_value: SortDirectionValue = Field(default="desc", alias="direction")

    @model_validator(mode="after")
    def validate_exclusive_search(self) -> Self:
        """Reject simultaneous substring and exact-name filters."""
        if self.search_query_text and self.exact_profile_name is not MISSING:
            raise PydanticCustomError("search_exclusive", "Choose q or exact_name", {"related_fields": ("q", "exact_name")})
        return self


class EquipmentUsageInput(CursorPageInput):
    """Accept pagination for one equipment relationship kind."""

    usage_relation_kind: UsageRelationKind | MISSING = Field(default=MISSING, alias="relation")


class CursorPageResponse[T: ProtocolOutputModel](ProtocolOutputModel):
    """Return one cursor-paginated page of public output items."""

    page_item_records: list[T] = Field(alias="items")
    total_item_count: NonNegativeInt = Field(alias="total")
    next_page_cursor: OpaqueCursorTokenValue | None = Field(alias="next_cursor")


class NamedProfileReference(ProtocolOutputModel):
    """Identify a named profile by stable ID and display name."""

    equipment_profile_identifier: ResourceIdentifierValue = Field(alias="id")
    profile_display_name: EquipmentProfileNameValue = Field(alias="name")


class StoredProfileSummaryRecord(NamedProfileReference):
    """Summarize a profile together with status and revision."""

    profile_status_kind: ProfileStatusKind = Field(alias="status")
    profile_row_version: RecordRowVersionValue = Field(alias="row_version")


class EquipmentProfileDetailsRecord(ProtocolOutputModel):
    """Expose profile notes, timestamps, and capture-reference state."""

    profile_notes_text: EquipmentNotesValue = Field(alias="notes")
    created_at_utc: UtcTimestampValue
    updated_at_utc: UtcTimestampValue
    has_capture_references: bool


class EquipmentUsageRecord(ProtocolOutputModel):
    """Describe one resource that references an equipment profile."""

    referencing_resource_identifier: ResourceIdentifierValue = Field(alias="id")
    referencing_resource_name: Annotated[str, StringConstraints(min_length=1, max_length=256)] = Field(alias="name")
    usage_relationship_kind: Literal["equipment_setup", "asset"] = Field(alias="relation")


class EquipmentUsagePage(ProtocolOutputModel):
    """Return grouped usage counts and one page of usage items."""

    usage_counts_by_relation: UsageCountsByRelationKind = Field(alias="counts")
    usage_item_records: list[EquipmentUsageRecord] = Field(alias="items")
    next_page_cursor: OpaqueCursorTokenValue | None = Field(alias="next_cursor")


class EquipmentDeletionInput(ProtocolInputModel):
    """Confirm deletion of one versioned equipment resource."""

    expected_profile_version: RecordRowVersionValue = Field(alias="expected_version")
    deletion_confirmation_token: OpaqueCursorTokenValue = Field(alias="confirmation")


class DeletedEquipmentResource(ProtocolOutputModel):
    """Identify one successfully deleted resource."""

    deleted_resource_identifier: ResourceIdentifierValue = Field(alias="id")


class EquipmentDeletionImpactRecord(ProtocolOutputModel):
    """Report deletion blockers, usage counts, and confirmation state."""

    target_resource_identifier: ResourceIdentifierValue = Field(alias="id")
    resource_row_version: RecordRowVersionValue = Field(alias="row_version")
    is_deletion_allowed: bool = Field(alias="allowed")
    deletion_blocker_kinds: list[DeletionBlockerKind] = Field(alias="blockers")
    usage_counts_by_relation: UsageCountsByRelationKind = Field(alias="counts")
    deletion_confirmation_token: OpaqueCursorTokenValue | MISSING = Field(default=MISSING, alias="confirmation")

    @model_validator(mode="after")
    def validate_deletion_confirmation(self) -> Self:
        """Require confirmation exactly when deletion is allowed."""
        if self.is_deletion_allowed != (self.deletion_confirmation_token is not MISSING) or self.is_deletion_allowed == bool(
            self.deletion_blocker_kinds
        ):
            raise ValueError("Deletion eligibility, blockers and confirmation disagree")
        return self
