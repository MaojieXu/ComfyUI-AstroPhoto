"""Runtime-only resource reporting for the local workbench."""

from pydantic import Field

from ..core.resource_budget import ResourcePressureLevelType, ResourceWaitReasonCode
from .schema_models import ProtocolOutputModel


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
