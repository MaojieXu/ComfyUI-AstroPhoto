"""Reviewed operation scopes and cache receipts for the local workbench."""

from typing import Literal

from pydantic import Field

from .media import OperationIdempotencyKey
from .schema_models import ProtocolInputModel, ProtocolOutputModel, ProtocolQueryModel, ResourceIdentifierValue


class CacheInventoryQueryModel(ProtocolQueryModel):
    """Request per-node usage only when the storage panel needs it."""

    should_include_usage: bool = Field(default=False,alias="usage")


class NodeCacheUsageRecord(ProtocolOutputModel):
    """Explain which node owns each cache and why it can be retained."""

    storage_location_id: int
    canvas_display_name: str = Field(alias="canvas")
    canvas_node_identifier: str = Field(alias="node_id")
    cache_node_name: str = Field(alias="name")
    registered_node_type: str = Field(alias="type")
    published_output_bytes: int = Field(alias="used_bytes")
    temporary_file_bytes: int = Field(alias="temporary_bytes")
    retention_reason_code: Literal["busy","unknown","offline"] | None = Field(alias="reason")


class CacheUsageResponse(ProtocolOutputModel):
    """Describe live files and the eligible part of a requested cleanup."""

    node_usage_entries: list[NodeCacheUsageRecord] = Field(alias="nodes")
    releasable_cache_bytes: int = Field(alias="releasable_bytes")
    released_cache_bytes: int = Field(alias="released_bytes")
    confirmed_cache_generations: list[int] = Field(default_factory=list,alias="generations")
    storage_confirmation_token: str | None = Field(default=None,alias="confirmation")


class StorageImpactRequest(ProtocolInputModel):
    """Describe the operation whose current consequences the user wants to see."""

    storage_action_kind: Literal["cache_clear","migration","retire","detach","archive"] = Field(alias="action")
    storage_location_id: ResourceIdentifierValue | None = None
    destination_location_id: ResourceIdentifierValue | None = None
    selected_asset_ids: list[ResourceIdentifierValue] | None = Field(default=None,alias="asset_ids",min_length=1)


class StorageImpactResponse(ProtocolOutputModel):
    """Present a scoped confirmation with counts and the reasons for any exclusions."""

    affected_asset_count: int = Field(alias="asset_count")
    affected_file_count: int = Field(alias="file_count")
    total_storage_bytes: int = Field(alias="total_bytes")
    affected_location_counts: dict[str,int] = Field(alias="locations")
    blocking_operation_ids: list[int] = Field(alias="operations")
    storage_action_blockers: list[str] = Field(alias="blockers")
    skipped_assets_by_reason: dict[str,list[int]] = Field(alias="skipped")
    storage_confirmation_token: str | None = Field(alias="confirmation")


class StorageTransferRequest(StorageImpactRequest):
    """Admit only an unchanged, user-confirmed asset selection."""

    storage_confirmation_token: str = Field(alias="confirmation",min_length=1,max_length=1024)
    operation_idempotency_key: OperationIdempotencyKey = Field(alias="idempotency_key")


class StorageRetirementRequest(ProtocolInputModel):
    """Require an explicit decision for normal retirement or permanent loss."""

    expected_location_version: ResourceIdentifierValue = Field(alias="expected_version")
    storage_confirmation_token: str = Field(alias="confirmation",min_length=1,max_length=1024)


class CacheClearRequest(ProtocolInputModel):
    """Authorize removal of only reviewed generation identifiers."""

    storage_location_id: ResourceIdentifierValue | None = None
    confirmed_cache_generations: list[ResourceIdentifierValue] = Field(alias="generations",min_length=1)
    storage_confirmation_token: str = Field(alias="confirmation",min_length=1,max_length=1024)
