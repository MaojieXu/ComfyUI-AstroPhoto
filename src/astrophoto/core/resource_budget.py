"""Evaluate admission from a single immutable resource snapshot, with no process side effects."""

from dataclasses import dataclass
from typing import Literal

type ResourceWaitReasonCode = Literal["memory_budget","system_memory","cpu_capacity","foreground_busy","sample_unavailable","limits_unavailable"]
type ResourcePressureLevelType = Literal["normal","trim_cache","close_idle","pause_background","pause_compute","critical"]
type ResourceWorkloadKind = Literal["inspector","preview","node","import","storage","archive","validation"]


@dataclass(frozen=True,slots=True)
class ResourceBudgetSnapshot:
    """Include only current measured use and unmaterialized grants in the admission snapshot."""

    managed_memory_limit_bytes: int
    minimum_system_free_bytes: int
    managed_memory_bytes: int | None
    reserved_growth_bytes: int
    available_physical_bytes: int | None
    available_commit_bytes: int | None
    maximum_cpu_slots: int
    occupied_cpu_slots: int
    is_background_paused: bool = False
    is_compute_paused: bool = False
    is_foreground_busy: bool = False
    is_process_control_enforced: bool = True


@dataclass(frozen=True,slots=True)
class ExecutionResourceRequest:
    """Charge incremental allocation and CPU demand for one operation generation."""

    execution_owner_key: str
    resource_workload_kind: ResourceWorkloadKind
    requested_growth_bytes: int
    requested_cpu_slots: int = 1
    is_idle_only: bool = False
    is_process_required: bool = False
    is_continuation_request: bool = False
    replacement_startup_bytes: int = 0


@dataclass(frozen=True,slots=True)
class ResourceAdmissionResult:
    """Classify transient contention separately from a permanently impossible request."""

    admission_action_kind: Literal["admit","wait","reject"]
    admission_reason_code: ResourceWaitReasonCode | None = None
    memory_deficit_bytes: int | None = None


def evaluate_resource_request(resource_budget_snapshot: ResourceBudgetSnapshot, execution_resource_request: ExecutionResourceRequest) -> ResourceAdmissionResult:
    """Check projected growth against every independent ceiling exactly once.

    Args:
        resource_budget_snapshot: Consistent observation and reservations before the request.
        execution_resource_request: New demand, excluding the caller's existing allocation.
    """
    requested_growth_bytes = execution_resource_request.requested_growth_bytes
    if requested_growth_bytes < 0 or execution_resource_request.requested_cpu_slots<0:
        raise ValueError("Invalid execution demand")
    if requested_growth_bytes > resource_budget_snapshot.managed_memory_limit_bytes:
        return ResourceAdmissionResult("reject","memory_budget",requested_growth_bytes-resource_budget_snapshot.managed_memory_limit_bytes)
    if execution_resource_request.requested_cpu_slots>resource_budget_snapshot.maximum_cpu_slots:
        return ResourceAdmissionResult("reject","cpu_capacity")
    if execution_resource_request.is_process_required and not resource_budget_snapshot.is_process_control_enforced:
        return ResourceAdmissionResult("reject","limits_unavailable")
    if (resource_budget_snapshot.managed_memory_bytes is None or resource_budget_snapshot.available_physical_bytes is None
        or resource_budget_snapshot.available_commit_bytes is None):
        return ResourceAdmissionResult("wait","sample_unavailable")
    required_growth_bytes = resource_budget_snapshot.reserved_growth_bytes+requested_growth_bytes
    managed_headroom_bytes = resource_budget_snapshot.managed_memory_limit_bytes-resource_budget_snapshot.managed_memory_bytes
    system_headroom_bytes = min(resource_budget_snapshot.available_physical_bytes,
                                resource_budget_snapshot.available_commit_bytes)-resource_budget_snapshot.minimum_system_free_bytes
    if required_growth_bytes>min(managed_headroom_bytes,system_headroom_bytes) or system_headroom_bytes<=0:
        return ResourceAdmissionResult("wait","system_memory" if system_headroom_bytes<=managed_headroom_bytes else "memory_budget",
                                       max(0,required_growth_bytes-min(managed_headroom_bytes,system_headroom_bytes)))
    if not execution_resource_request.is_continuation_request:
        if execution_resource_request.is_idle_only and resource_budget_snapshot.is_foreground_busy:
            return ResourceAdmissionResult("wait","foreground_busy")
        if resource_budget_snapshot.is_compute_paused or (
            resource_budget_snapshot.is_background_paused and execution_resource_request.resource_workload_kind in ("archive","import","storage")
        ):
            return ResourceAdmissionResult("wait","memory_budget")
    if resource_budget_snapshot.occupied_cpu_slots+execution_resource_request.requested_cpu_slots>resource_budget_snapshot.maximum_cpu_slots:
        return ResourceAdmissionResult("wait","cpu_capacity")
    return ResourceAdmissionResult("admit")
