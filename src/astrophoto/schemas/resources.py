"""Runtime-only resource reporting for the local workbench."""

from typing import Literal

from pydantic import Field, model_validator

from ..core.resource_budget import ResourcePressureLevelType, ResourceWaitReasonCode
from .schema_models import ProtocolInputModel, ProtocolOutputModel, ProtocolQueryModel


class ResourceWaitRecord(ProtocolOutputModel):
    """Associate resource contention with its original operation or preview."""

    execution_owner_key: str = Field(alias="owner")
    resource_wait_reason: ResourceWaitReasonCode = Field(alias="wait_reason")
    memory_deficit_bytes: int | None = None


class ResourceUsageSnapshot(ProtocolOutputModel):
    """Expose only aggregate measurements and truthful enforcement state."""

    managed_memory_bytes: int | None
    reserved_growth_bytes: int
    available_physical_bytes: int | None
    available_commit_bytes: int | None
    managed_cpu_percent: float | None
    waiting_task_count: int
    resource_pressure_level: ResourcePressureLevelType = Field(alias="pressure_level")
    is_memory_limit_enforced: bool = Field(alias="memory_limit_enforced")
    is_cpu_limit_enforced: bool = Field(alias="cpu_limit_enforced")
    active_memory_limit_bytes: int | None
    active_cpu_limit_percent: int | None
    resource_wait_entries: list[ResourceWaitRecord] = Field(alias="waiting")


class ResourceReleaseReceipt(ProtocolOutputModel):
    """Distinguish dropped cache references from newly available physical memory."""

    evicted_cache_bytes: int
    closed_session_count: int
    skipped_release_reasons: list[str] = Field(alias="skipped_reasons")
    resource_usage_snapshot: ResourceUsageSnapshot = Field(alias="status")


class ResourceDetailsQueryModel(ProtocolQueryModel):
    """Read one filtered, bounded window of active resources."""

    resource_view_kind: Literal["memory", "disk", "process"] = Field(alias="view")
    target_canvas_id: int | None = Field(default=None, gt=0, alias="canvas_id")
    canvas_node_id: str | None = Field(default=None, min_length=1, max_length=128, alias="node_id")
    media_operation_id: int | None = Field(default=None, gt=0, alias="operation_id")
    resource_execution_id: int | None = Field(default=None, gt=0, alias="execution_id")
    runtime_resource_id: int | None = Field(default=None, gt=0, alias="resource_id")
    resource_page_cursor: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}:[0-9]{1,20}:[0-9]{1,20}$", alias="cursor")
    resource_page_item_count: int = Field(default=50, ge=1, le=100, alias="limit")

    @model_validator(mode="after")
    def validate_resource_owner(self):
        """Reject node selectors without canvas identity and conflicting ownership."""
        if (self.canvas_node_id and not self.target_canvas_id) or (self.target_canvas_id and self.media_operation_id):
            raise ValueError("Invalid resource owner")
        return self


class ResourceTraceInput(ProtocolInputModel):
    """Request a diagnostic override for this runtime only."""

    is_tracing_enabled: bool = Field(alias="enabled")


class ResourceTraceStatus(ProtocolOutputModel):
    """Report diagnostic availability separately from current allocations."""

    is_tracing_enabled: bool = Field(alias="enabled")
    is_writer_available: bool = Field(alias="available")
    dropped_event_count: int


class ResourceDetailsPage(ProtocolOutputModel):
    """Return bounded scalar snapshots, never native handles or file paths."""

    application_runtime_id: str = Field(alias="runtime_id")
    resource_snapshot_sequence: int = Field(alias="snapshot_sequence")
    resource_sample_time: str = Field(alias="sampled_at")
    runtime_resource_items: list[dict] = Field(alias="items")
    next_resource_cursor: str | None = Field(alias="next_cursor")
    resource_trace_status: ResourceTraceStatus = Field(alias="diagnostics")
