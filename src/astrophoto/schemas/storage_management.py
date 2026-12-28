"""Workbench-only contracts for disk enrollment and library allocation policies."""

from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from .schema_models import MAX_JAVASCRIPT_SAFE_INTEGER, ProtocolInputModel, ProtocolOutputModel, ResourceIdentifierValue

type StorageLocationPurposeType = Literal["assets", "cache"]
type StorageAllocationMode = Literal["priority", "balanced", "pinned"]
type StorageDirectoryPurposeType = Literal["location", "reconnect", "backup", "restore"]
type StorageLocationName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128, pattern=r"^[^\r\n\x00]+$")]
type StorageCapacityBytes = Annotated[int, Field(ge=0, le=MAX_JAVASCRIPT_SAFE_INTEGER)]


class StorageDirectoryRequest(ProtocolInputModel):
    """Scope the native folder picker to one intended operation."""

    directory_selection_purpose: StorageDirectoryPurposeType = Field(alias="purpose")
    dialog_language_code: Literal["en", "zh"] = Field(default="en", alias="language")


class StorageDirectorySelectionInput(ProtocolInputModel):
    """Present the server-signed directory, checked again against its live identity."""

    selected_directory_path: str = Field(alias="path", min_length=1, max_length=32767)
    directory_selection_token: str = Field(alias="token", min_length=1, max_length=1024)


class StorageDirectoryResponse(ProtocolOutputModel):
    """Report the picker outcome and a purpose-bound grant without registering a location."""

    dialog_result_status: Literal["selected", "cancelled", "busy", "unavailable"] = Field(alias="status")
    selected_directory_path: str | None = Field(default=None, alias="path")
    directory_selection_token: str | None = Field(default=None, alias="token")
    storage_volume_id: int | None = Field(default=None, alias="volume_id")
    volume_free_bytes: StorageCapacityBytes | None = Field(default=None, alias="free_bytes")


class StorageLocationCreationRequest(StorageDirectorySelectionInput):
    """Enroll a new directory, optionally preferring it for the selected purpose."""

    storage_location_name: StorageLocationName = Field(alias="name")
    storage_location_purpose: StorageLocationPurposeType = Field(alias="purpose")
    volume_reserved_bytes: StorageCapacityBytes = Field(default=0, alias="reserved_bytes")
    expected_volume_version: ResourceIdentifierValue | None = None
    location_cache_limit_bytes: StorageCapacityBytes = Field(default=0, alias="cache_limit_bytes")
    should_prefer_location: bool = Field(default=False, alias="prefer")
    expected_policy_version: ResourceIdentifierValue


class StorageLocationPatch(ProtocolInputModel):
    """Update the label, shared reserve or local cache ceiling without moving files."""

    expected_location_version: ResourceIdentifierValue = Field(alias="expected_version")
    storage_location_name: StorageLocationName | None = Field(default=None, alias="name")
    expected_volume_version: ResourceIdentifierValue | None = None
    volume_reserved_bytes: StorageCapacityBytes | None = Field(default=None, alias="reserved_bytes")
    location_cache_limit_bytes: StorageCapacityBytes | None = Field(default=None, alias="cache_limit_bytes")

    @model_validator(mode="after")
    def validate_location_patch(self) -> Self:
        """Reject explicit nulls and reserve edits without a volume revision."""
        if any(getattr(self, location_field_name) is None for location_field_name in self.model_fields_set):
            raise ValueError("Location settings cannot be cleared")
        if (self.volume_reserved_bytes is None) != (self.expected_volume_version is None):
            raise ValueError("Reserve edits require the volume revision")
        return self


class StorageReconnectRequest(StorageDirectorySelectionInput):
    """Rebind an offline drive only after matching all ownership evidence."""

    expected_location_version: ResourceIdentifierValue = Field(alias="expected_version")


class StoragePolicyPath(ProtocolInputModel):
    """Constrain policy URLs to one of the two independent purposes."""

    storage_location_purpose: StorageLocationPurposeType = Field(alias="purpose")


class StoragePolicyPatch(ProtocolInputModel):
    """Apply a complete order and preferences for one purpose."""

    expected_policy_version: ResourceIdentifierValue = Field(alias="expected_version")
    storage_allocation_mode: StorageAllocationMode = Field(alias="mode")
    ordered_location_ids: list[ResourceIdentifierValue] = Field(alias="location_ids", min_length=1)
    preferred_location_id: ResourceIdentifierValue | None = None
    should_group_batch: bool = Field(default=True, alias="group_batch")
    is_split_suggestion_enabled: bool = Field(default=True, alias="suggest_split")

    @model_validator(mode="after")
    def validate_pinned_location(self) -> Self:
        """Require one explicit default only when the mode fixes a location."""
        if (self.storage_allocation_mode == "pinned") != (self.preferred_location_id is not None):
            raise ValueError("Pinned mode requires a preferred location")
        if self.preferred_location_id is not None and self.preferred_location_id not in self.ordered_location_ids:
            raise ValueError("Preferred location is outside this policy")
        return self


class StoragePolicySnapshot(ProtocolOutputModel):
    """Describe current allocation order and version for a single purpose."""

    storage_location_purpose: StorageLocationPurposeType = Field(alias="purpose")
    policy_row_version: int = Field(alias="version")
    storage_allocation_mode: StorageAllocationMode = Field(alias="mode")
    ordered_location_ids: list[int] = Field(alias="location_ids")
    preferred_location_id: int | None
    should_group_batch: bool = Field(alias="group_batch")
    is_split_suggestion_enabled: bool = Field(alias="suggest_split")


class StorageLocationSnapshot(ProtocolOutputModel):
    """Separate location facts from current volume statistics."""

    storage_location_id: int = Field(alias="id")
    storage_location_name: str = Field(alias="name")
    location_directory_path: str = Field(alias="path")
    location_row_version: int = Field(alias="version")
    location_availability_status: Literal["online","offline","mismatch","readonly"] = Field(alias="status")
    storage_volume_id: int = Field(alias="volume_id")
    volume_row_version: int = Field(alias="volume_version")
    volume_reserved_bytes: int = Field(alias="reserved_bytes")
    volume_free_bytes: int | None = Field(alias="free_bytes")
    volume_total_bytes: int | None = Field(alias="total_bytes")
    location_cache_limit_bytes: int = Field(alias="cache_limit_bytes")


class StorageCatalogResponse(ProtocolOutputModel):
    """Respond with both ordered policies and their shared location records."""

    storage_location_entries: list[StorageLocationSnapshot] = Field(alias="locations")
    storage_policy_entries: list[StoragePolicySnapshot] = Field(alias="policies")
    minimum_free_bytes: int
    system_cache_limit_bytes: int
