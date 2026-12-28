"""Coordinate process creation, transient memory, CPU slots and pressure for one application."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial
from itertools import count
from pathlib import Path
from uuid import uuid4

import psutil

from ...core.config.preferences import RuntimeResourcePreferences
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.logging import write_fallback_message
from ...core.resource_budget import (
    ExecutionResourceRequest,
    ResourceAdmissionResult,
    ResourceBudgetSnapshot,
    evaluate_resource_request,
)
from ...core.resource_lifecycle import bind_resource_observer
from ...nodes.processes import IdleSessionProvider, ManagedProcessOptions, ManagedProcessSession, bind_process_launcher
from ...schemas.resources import ResourceReleaseReceipt, ResourceUsageSnapshot, ResourceWaitRecord
from ...storage.workers.pool import StorageWorkerPool
from .pressure import RESOURCE_SAMPLE_INTERVAL_SECONDS, RESUME_THRESHOLD_PERCENT, WORKER_EXIT_TIMEOUT_SECONDS, ResourcePressureState
from .registry import RuntimeResourceRegistry
from .windows_jobs import WindowsJobController, read_system_capacity

_RESOURCE_DISPATCH_PRIORITY = {"inspector":0,"preview":1,"node":2,"validation":2,"import":3,"storage":3,"archive":4}
_BACKGROUND_WORKLOAD_KINDS = frozenset(("import","storage","archive"))
_AGING_INTERVAL_SECONDS = 5.0


@dataclass(slots=True)
class ExecutionResourceLeaseToken:
    """Keep the reservation for exactly one owner and generation."""

    resource_lease_id: int
    execution_resource_request: ExecutionResourceRequest
    process_execution_generation: int | None = None
    baseline_private_bytes: int = 0
    consumed_growth_bytes: int = 0

    @property
    def reserved_growth_bytes(self) -> int:
        """Exclude growth already measured inside the process group."""
        return max(0,self.execution_resource_request.requested_growth_bytes-self.consumed_growth_bytes)


@dataclass(frozen=True,slots=True)
class ReclaimableCacheBinding:
    """Let the cache owner inspect and discard its own nonessential memory."""

    cache_usage_callback: Callable[[],int]
    resource_release_callback: Callable[[bool],int]


@dataclass(slots=True)
class ReclaimableWorkerState:
    """Only a single, rebuildable, read-only compute interval may be interrupted."""

    managed_worker_session:ManagedProcessSession
    cancellation_start_time:float|None=None
    is_worker_terminated:bool=False


class RuntimeResourceManager:
    """Publish measurements and serialize all budget decisions for one AstroPhoto instance."""

    def __init__(self,runtime_resource_preferences: RuntimeResourcePreferences,*,application_runtime_id: str | None = None,is_sampling_enabled: bool=True) -> None:
        """Create one independent set of counters and a parent process group.

        Args:
            runtime_resource_preferences: Validated startup budget.
            application_runtime_id: Shared application instance identity.
            is_sampling_enabled: Whether to sample the host or accept injected observations.
        """
        self.runtime_resource_registry = RuntimeResourceRegistry(application_runtime_id or str(uuid4()))
        self._waiting_since_by_id: dict[int,float] = {}
        self._last_interactive_time = float("-inf")
        self.runtime_resource_preferences=runtime_resource_preferences
        self.resource_budget_lock=threading.Condition(threading.RLock())
        self._sample_access_lock=threading.Lock()
        self._reclamation_access_lock=threading.Lock()
        self._resource_shutdown_event=threading.Event()
        self._resource_sequence_counter=count(1)
        self._runtime_pressure_state=ResourcePressureState()
        self._resource_leases_by_id: dict[int,ExecutionResourceLeaseToken]={}
        self._waiting_requests_by_id: dict[int,tuple[ExecutionResourceRequest,ResourceAdmissionResult]]={}
        self._cache_owners_by_key: dict[str,ReclaimableCacheBinding]={}
        self._worker_reclamation_lock=threading.Lock()
        self._reclaimable_workers_by_generation:dict[int,ReclaimableWorkerState]={}
        self._last_recovery_sample_time:float|None=None
        self._session_providers_by_key: dict[str,IdleSessionProvider]={}
        self.compute_worker_pool = StorageWorkerPool(0,max(1,os.cpu_count() or 1))
        self.register_idle_session("compute",self.compute_worker_pool.read_idle_session)
        self._private_bytes_by_generation: dict[int,int]={}
        self._resource_release_receipt: ResourceReleaseReceipt|None=None
        self._measured_memory_bytes: int | None=None
        self._available_physical_bytes: int|None=None
        self._available_commit_bytes: int|None=None
        self._managed_cpu_percent: float|None=None
        self._previous_cpu_sample: tuple[float,float]|None=None
        self._active_memory_limit_bytes: int|None=None
        self._active_cpu_limit_percent: int|None=None
        self._is_settings_pending=True
        self._is_sample_valid=False
        self._is_sampling_enabled=is_sampling_enabled
        self._resource_monitor_thread: threading.Thread | None = None
        self._process_group_controller: WindowsJobController|None=None
        self._logical_processor_count=max(1,os.cpu_count() or 1)
        if is_sampling_enabled and os.name=="nt":
            try:
                self._logical_processor_count=max(1,len(psutil.Process().cpu_affinity()))
                self._process_group_controller=WindowsJobController()
                self._process_group_controller.process_exit_callback = partial(self.runtime_resource_registry.update_process_state,
                    execution_owner_key="", resource_execution_id=0, managed_process_state="exit")
            except (OSError,psutil.Error) as group_creation_error:
                write_fallback_message(f"stage=resource_group exception={type(group_creation_error).__name__}")
        if is_sampling_enabled:
            self.measure_resource_usage()

    def start_resource_monitor(self) -> None:
        """Start one pressure sampler after the application's service owners are ready."""
        if not self._is_sampling_enabled or self._resource_monitor_thread:
            return
        self._resource_monitor_thread=threading.Thread(target=self._watch_resource_pressure,daemon=True,name="astrophoto-resource-pressure")
        self._resource_monitor_thread.start()

    def _watch_resource_pressure(self) -> None:
        """Run bounded reclamation outside the budget lock while the application is active."""
        while not self._resource_shutdown_event.wait(RESOURCE_SAMPLE_INTERVAL_SECONDS):
            try:
                self.measure_resource_usage()
                self.compute_worker_pool.close_expired_workers(10)
                if self.runtime_resource_preferences.is_automatic_reclamation_enabled and self._has_resource_pressure():
                    self.release_idle_resources(is_manual_request=False)
            except Exception as pressure_monitor_error:
                write_fallback_message(f"stage=monitor_resources exception={type(pressure_monitor_error).__name__}")

    def _has_resource_pressure(self) -> bool:
        """Read measured pressure without counting future reservations as physical use."""
        with self.resource_budget_lock:
            return self._is_sample_valid and (self._runtime_pressure_state.current_pressure_level!="normal"
                or min(self._available_physical_bytes,self._available_commit_bytes)<=self.runtime_resource_preferences.minimum_system_free_bytes)

    def apply_resource_preferences(self,runtime_resource_preferences: RuntimeResourcePreferences) -> None:
        """Publish software admission rules immediately, deferring native settings outside the file lock.

        Args:
            runtime_resource_preferences: Saved values belonging to this application.
        """
        with self.resource_budget_lock:
            self.runtime_resource_preferences=runtime_resource_preferences
            self._is_settings_pending=True
            self.resource_budget_lock.notify_all()

    def _apply_pending_limits(self) -> None:
        """Avoid tightening hard commit limits under a running computation."""
        with self.resource_budget_lock:
            if not self._is_settings_pending or not self._process_group_controller:
                return
            pending_resource_preferences=self.runtime_resource_preferences
            if self._active_memory_limit_bytes and pending_resource_preferences.managed_memory_limit_bytes<self._active_memory_limit_bytes:
                if self._resource_leases_by_id or not self._is_sample_valid or sum(self._private_bytes_by_generation.values())>pending_resource_preferences.managed_memory_limit_bytes:
                    return
        is_memory_enforced,is_cpu_enforced=self._process_group_controller.apply_resource_limits(
            pending_resource_preferences.managed_memory_limit_bytes,pending_resource_preferences.managed_cpu_limit_percent
        )
        with self.resource_budget_lock:
            self._active_memory_limit_bytes=pending_resource_preferences.managed_memory_limit_bytes if is_memory_enforced else None
            self._active_cpu_limit_percent=pending_resource_preferences.managed_cpu_limit_percent if is_cpu_enforced else None
            self._is_settings_pending=pending_resource_preferences!=self.runtime_resource_preferences

    def measure_resource_usage(self) -> None:
        """Reconcile private bytes, cache ownership and elapsed group CPU away from admission."""
        if not self._is_sampling_enabled:
            return
        with self._sample_access_lock:
            self._apply_pending_limits()
            with self.resource_budget_lock:
                reclaimable_cache_bindings=tuple(self._cache_owners_by_key.values())
            try:
                physical_free_bytes,commit_free_bytes=read_system_capacity()
                process_usage_snapshot=self._process_group_controller.read_process_usage() if self._process_group_controller else None
                host_preview_cache_bytes=sum(cache_owner_binding.cache_usage_callback() for cache_owner_binding in reclaimable_cache_bindings)
                current_sample_time=time.monotonic()
                if process_usage_snapshot and self._previous_cpu_sample:
                    previous_sample_time,previous_cpu_seconds=self._previous_cpu_sample
                    elapsed_sample_seconds=current_sample_time-previous_sample_time
                    if elapsed_sample_seconds>=RESOURCE_SAMPLE_INTERVAL_SECONDS:
                        self._managed_cpu_percent=max(0.0,min(100.0,
                            (process_usage_snapshot.group_cpu_seconds-previous_cpu_seconds)*100/(elapsed_sample_seconds*self._logical_processor_count)))
                        self._previous_cpu_sample=(current_sample_time,process_usage_snapshot.group_cpu_seconds)
                elif process_usage_snapshot:
                    self._previous_cpu_sample=(current_sample_time,process_usage_snapshot.group_cpu_seconds)
                self.record_usage_snapshot(
                    physical_free_bytes,commit_free_bytes,process_usage_snapshot.private_bytes_by_generation if process_usage_snapshot else {},
                    host_preview_cache_bytes,
                )
            except (OSError,psutil.Error,AttributeError):
                self.record_usage_snapshot(None,None,{},None)

    def record_usage_snapshot(
        self,available_physical_bytes: int|None,available_commit_bytes: int|None,
        private_bytes_by_generation: dict[int,int],host_preview_cache_bytes: int|None,
    ) -> None:
        """Apply one sample and account for allocations that have become visible.

        Args:
            available_physical_bytes: Physical memory still available to processes.
            available_commit_bytes: System commit headroom.
            private_bytes_by_generation: Current child usage, deduplicated by native job membership.
            host_preview_cache_bytes: Attributable cache memory still owned by the application.
        """
        with self.resource_budget_lock:
            self._available_physical_bytes=available_physical_bytes
            self._available_commit_bytes=available_commit_bytes
            self._is_sample_valid=available_physical_bytes is not None and available_commit_bytes is not None and host_preview_cache_bytes is not None
            self._measured_memory_bytes=sum(private_bytes_by_generation.values())+host_preview_cache_bytes if host_preview_cache_bytes is not None else None
            self._private_bytes_by_generation=private_bytes_by_generation
            self.runtime_resource_registry.update_process_samples(private_bytes_by_generation)
            attributed_bytes_by_generation: dict[int,int] = {}
            for execution_lease_token in self._resource_leases_by_id.values():
                process_execution_generation = execution_lease_token.process_execution_generation
                if process_execution_generation is not None:
                    observed_private_bytes = private_bytes_by_generation.get(process_execution_generation,0)
                    attributed_growth_bytes = attributed_bytes_by_generation.get(process_execution_generation,0)
                    execution_lease_token.consumed_growth_bytes = min(
                        execution_lease_token.execution_resource_request.requested_growth_bytes,
                        max(0, observed_private_bytes - execution_lease_token.baseline_private_bytes - attributed_growth_bytes))
                    attributed_bytes_by_generation[process_execution_generation] = attributed_growth_bytes + execution_lease_token.consumed_growth_bytes
            if not self._is_sample_valid:
                self._managed_cpu_percent=None
            has_system_headroom=self._is_sample_valid and min(available_physical_bytes,available_commit_bytes)>self.runtime_resource_preferences.minimum_system_free_bytes
            memory_usage_percent=self._measured_memory_bytes*100/self.runtime_resource_preferences.managed_memory_limit_bytes if self._is_sample_valid else None
            current_sample_time=time.monotonic()
            if (not self._is_sampling_enabled or not has_system_headroom or memory_usage_percent>=RESUME_THRESHOLD_PERCENT
                or self._last_recovery_sample_time is None or current_sample_time-self._last_recovery_sample_time>=RESOURCE_SAMPLE_INTERVAL_SECONDS):
                self._runtime_pressure_state.record_pressure_sample(memory_usage_percent,has_system_headroom)
                self._last_recovery_sample_time=current_sample_time if has_system_headroom else None
            self.resource_budget_lock.notify_all()

    def _build_budget_snapshot(self) -> ResourceBudgetSnapshot:
        """Collect the live grants and queue state in the admission critical section."""
        current_resource_preferences=self.runtime_resource_preferences
        active_lease_tokens=self._resource_leases_by_id.values()
        return ResourceBudgetSnapshot(
            current_resource_preferences.managed_memory_limit_bytes,current_resource_preferences.minimum_system_free_bytes,
            self._measured_memory_bytes,sum(resource_lease_token.reserved_growth_bytes for resource_lease_token in active_lease_tokens),
            self._available_physical_bytes,self._available_commit_bytes,
            max(1,self._logical_processor_count*current_resource_preferences.managed_cpu_limit_percent//(200 if self._runtime_pressure_state.is_background_paused else 100)),
            sum(resource_lease_token.execution_resource_request.requested_cpu_slots for resource_lease_token in active_lease_tokens),
            self._runtime_pressure_state.is_background_paused,self._runtime_pressure_state.is_compute_paused,
            any(resource_lease_token.execution_resource_request.resource_workload_kind!="archive" for resource_lease_token in active_lease_tokens)
            or any(waiting_resource_request.resource_workload_kind!="archive" for waiting_resource_request,_ in self._waiting_requests_by_id.values()),
            bool(self._active_cpu_limit_percent and self._active_memory_limit_bytes),
        )

    def read_resource_status(self) -> ResourceUsageSnapshot:
        """Read one coherent snapshot without invoking the operating system or storage."""
        with self.resource_budget_lock:
            resource_budget_snapshot=self._build_budget_snapshot()
            wait_records_by_owner: dict[str, ResourceWaitRecord] = {}
            for waiting_resource_request, resource_admission_result in self._waiting_requests_by_id.values():
                execution_owner_key = waiting_resource_request.execution_owner_key
                previous_wait_record = wait_records_by_owner.get(execution_owner_key)
                if previous_wait_record and (previous_wait_record.memory_deficit_bytes or 0) >= (resource_admission_result.memory_deficit_bytes or 0):
                    continue
                wait_records_by_owner[execution_owner_key] = ResourceWaitRecord(
                    owner=execution_owner_key,
                    wait_reason=resource_admission_result.admission_reason_code,
                    memory_deficit_bytes=resource_admission_result.memory_deficit_bytes,
                )
            return ResourceUsageSnapshot(
                managed_memory_bytes=self._measured_memory_bytes,reserved_growth_bytes=resource_budget_snapshot.reserved_growth_bytes,
                available_physical_bytes=self._available_physical_bytes,available_commit_bytes=self._available_commit_bytes,
                managed_cpu_percent=self._managed_cpu_percent, waiting_task_count=len(wait_records_by_owner),
                pressure_level=self._runtime_pressure_state.current_pressure_level,
                memory_limit_enforced=self._active_memory_limit_bytes==self.runtime_resource_preferences.managed_memory_limit_bytes,
                cpu_limit_enforced=self._active_cpu_limit_percent==self.runtime_resource_preferences.managed_cpu_limit_percent,
                active_cpu_limit_percent=self._active_cpu_limit_percent,active_memory_limit_bytes=self._active_memory_limit_bytes,
                waiting=list(wait_records_by_owner.values()),
            )

    def _should_defer_dispatch(self, resource_request_id: int, execution_resource_request: ExecutionResourceRequest,
                               resource_budget_snapshot: ResourceBudgetSnapshot) -> bool:
        """Order eligible requests without preempting active work.

        Args:
            resource_request_id: Monotonic arrival order.
            execution_resource_request: New work after hard admission checks.
            resource_budget_snapshot: Same budget used for admission.
        """
        if execution_resource_request.is_continuation_request:
            return False
        dispatch_check_time = time.monotonic()

        def calculate_dispatch_order(waiting_request_id: int, waiting_resource_request: ExecutionResourceRequest) -> tuple[int,int]:
            """Promote eligible work by age and break ties by arrival.

            Args:
                waiting_request_id: Original request sequence.
                waiting_resource_request: Candidate workload.
            """
            elapsed_wait_seconds = dispatch_check_time-self._waiting_since_by_id.get(waiting_request_id,dispatch_check_time)
            workload_priority_rank = _RESOURCE_DISPATCH_PRIORITY[waiting_resource_request.resource_workload_kind]
            return max(0,workload_priority_rank-int(elapsed_wait_seconds/_AGING_INTERVAL_SECONDS)),waiting_request_id

        request_dispatch_order = calculate_dispatch_order(resource_request_id,execution_resource_request)
        if execution_resource_request.resource_workload_kind in _BACKGROUND_WORKLOAD_KINDS and request_dispatch_order[0] > 0:
            active_background_count = sum(active_lease_token.execution_resource_request.resource_workload_kind in _BACKGROUND_WORKLOAD_KINDS
                                          for active_lease_token in self._resource_leases_by_id.values())
            if any(active_lease_token.execution_resource_request.resource_workload_kind in ("inspector","preview","node")
                   for active_lease_token in self._resource_leases_by_id.values()):
                self._last_interactive_time = dispatch_check_time
            if active_background_count >= 1 + (dispatch_check_time-self._last_interactive_time)/RESOURCE_SAMPLE_INTERVAL_SECONDS:
                return True
        return any(calculate_dispatch_order(waiting_request_id,waiting_resource_request)<request_dispatch_order
                   and evaluate_resource_request(resource_budget_snapshot,waiting_resource_request).admission_action_kind=="admit"
                   for waiting_request_id,(waiting_resource_request,_) in self._waiting_requests_by_id.items())

    def acquire_execution_resources(
        self,execution_resource_request: ExecutionResourceRequest,cancellation_check_callback: Callable[[],None]|None=None,
        *, process_execution_generation: int|None=None,
    ) -> ExecutionResourceLeaseToken:
        """Issue one grant in priority order, making each wait observable and cancellable.

        Args:
            execution_resource_request: Additional memory and CPU requested before the next operation.
            cancellation_check_callback: Application cancellation or preview expiry check.
            process_execution_generation: Existing worker generation for a reused session.
        """
        with self.resource_budget_lock:
            resource_lease_id=next(self._resource_sequence_counter)
            if execution_resource_request.resource_workload_kind in ("inspector","preview","node"):
                self._last_interactive_time=time.monotonic()
        try:
            while True:
                if cancellation_check_callback:
                    cancellation_check_callback()
                with self.resource_budget_lock:
                    if self._resource_shutdown_event.is_set():
                        raise InterruptedError("Application stopping")
                    resource_budget_snapshot=self._build_budget_snapshot()
                    resource_admission_result=evaluate_resource_request(resource_budget_snapshot,execution_resource_request)
                    if resource_admission_result.admission_action_kind=="reject":
                        self.runtime_resource_registry.record_resource_event("resource.budget.reject",execution_id=resource_lease_id,
                            reason=resource_admission_result.admission_reason_code,requested_growth_bytes=execution_resource_request.requested_growth_bytes)
                        raise AstroPhotoError(
                            ApplicationErrorCode.RESOURCE_CONTROL_UNAVAILABLE if resource_admission_result.admission_reason_code=="limits_unavailable"
                            else ApplicationErrorCode.RESOURCE_LIMIT_EXCEEDED,
                            public_error_details={"reason":resource_admission_result.admission_reason_code,
                                "required_bytes":execution_resource_request.requested_growth_bytes,
                                "limit_bytes":resource_budget_snapshot.managed_memory_limit_bytes,
                                "deficit_bytes":resource_admission_result.memory_deficit_bytes},
                        )
                    if resource_admission_result.admission_action_kind=="admit" and not self._should_defer_dispatch(
                            resource_lease_id,execution_resource_request,resource_budget_snapshot):
                        granted_lease_token=ExecutionResourceLeaseToken(
                            resource_lease_id,execution_resource_request,process_execution_generation,
                            self._private_bytes_by_generation.get(process_execution_generation,0) if process_execution_generation else 0,
                        )
                        self._resource_leases_by_id[resource_lease_id]=granted_lease_token
                        self.runtime_resource_registry.record_resource_event("resource.budget.reserve",execution_id=resource_lease_id,
                            resource_lease_id=resource_lease_id,requested_growth_bytes=execution_resource_request.requested_growth_bytes)
                        if process_execution_generation is not None:
                            self.runtime_resource_registry.update_process_state(process_execution_generation,execution_resource_request.execution_owner_key,
                                                                        resource_lease_id,"busy")
                        return granted_lease_token
                    if resource_admission_result.admission_action_kind=="admit":
                        resource_admission_result=ResourceAdmissionResult("wait","foreground_busy")
                    if resource_lease_id not in self._waiting_requests_by_id:
                        self._waiting_since_by_id[resource_lease_id]=time.monotonic()
                        self.runtime_resource_registry.record_resource_event("resource.budget.wait",execution_id=resource_lease_id,
                            reason=resource_admission_result.admission_reason_code,memory_deficit_bytes=resource_admission_result.memory_deficit_bytes)
                        self.resource_budget_lock.notify_all()
                    self._waiting_requests_by_id[resource_lease_id]=(execution_resource_request,resource_admission_result)
                    self.resource_budget_lock.wait(timeout=RESOURCE_SAMPLE_INTERVAL_SECONDS)
        finally:
            with self.resource_budget_lock:
                self._waiting_requests_by_id.pop(resource_lease_id,None)
                self._waiting_since_by_id.pop(resource_lease_id,None)
                self.resource_budget_lock.notify_all()

    def update_execution_reservation(self, execution_lease_token: ExecutionResourceLeaseToken,
                                     requested_growth_bytes: int) -> ResourceAdmissionResult:
        """Increase an existing grant by only the unapproved increment without blocking a child pipe.

        Args:
            execution_lease_token: Lease issued before the associated work started.
            requested_growth_bytes: Updated peak growth relative to the original process baseline.
        """
        with self.resource_budget_lock:
            if self._resource_leases_by_id.get(execution_lease_token.resource_lease_id) is not execution_lease_token:
                raise InterruptedError("Inactive resource lease")
            previous_resource_request=execution_lease_token.execution_resource_request
            required_growth_bytes=max(0,requested_growth_bytes-max(previous_resource_request.requested_growth_bytes,execution_lease_token.consumed_growth_bytes))
            if not required_growth_bytes:
                return ResourceAdmissionResult("admit")
            if requested_growth_bytes>self.runtime_resource_preferences.managed_memory_limit_bytes:
                return ResourceAdmissionResult("reject","memory_budget",requested_growth_bytes-self.runtime_resource_preferences.managed_memory_limit_bytes)
            growth_admission_result=evaluate_resource_request(
                self._build_budget_snapshot(),replace(previous_resource_request,requested_growth_bytes=required_growth_bytes,
                                                      requested_cpu_slots=0,is_continuation_request=True)
            )
            if growth_admission_result.admission_action_kind=="admit":
                execution_lease_token.execution_resource_request=replace(previous_resource_request,requested_growth_bytes=requested_growth_bytes)
                self.runtime_resource_registry.record_resource_event("resource.budget.adjust",execution_id=execution_lease_token.resource_lease_id,
                                                            requested_growth_bytes=requested_growth_bytes)
            return growth_admission_result

    def release_execution_resources(self,execution_lease_token: ExecutionResourceLeaseToken) -> None:
        """Return an exact lease once, ignoring late and duplicate releases.

        Args:
            execution_lease_token: Original identity, not an operation ID that may be reused.
        """
        with self.resource_budget_lock:
            if self._resource_leases_by_id.get(execution_lease_token.resource_lease_id) is execution_lease_token:
                del self._resource_leases_by_id[execution_lease_token.resource_lease_id]
                self.runtime_resource_registry.record_resource_event("resource.budget.release",execution_id=execution_lease_token.resource_lease_id)
                if execution_lease_token.process_execution_generation is not None:
                    self.runtime_resource_registry.update_process_state(execution_lease_token.process_execution_generation,
                        execution_lease_token.execution_resource_request.execution_owner_key,execution_lease_token.resource_lease_id,"idle")
                self.resource_budget_lock.notify_all()

    @contextmanager
    def open_execution_scope(
        self,execution_resource_request: ExecutionResourceRequest,cancellation_check_callback: Callable[[],None]|None=None,
        *, process_execution_generation: int|None=None,
    ) -> Iterator[ExecutionResourceLeaseToken]:
        """Inject only this lease's launcher and return its resources on every exit path.

        Args:
            execution_resource_request: Additional demand for this operation.
            cancellation_check_callback: Check external cancellation while waiting.
            process_execution_generation: Existing process generation when reusing a session.

        Yields:
            Unique current reservation.
        """
        execution_lease_token=self.acquire_execution_resources(execution_resource_request,cancellation_check_callback,
                                                               process_execution_generation=process_execution_generation)
        try:
            with bind_resource_observer(partial(self.runtime_resource_registry.record_resource_change,execution_resource_request.execution_owner_key,
                                                execution_lease_token.resource_lease_id)), bind_process_launcher(
                    lambda managed_process_options:self.start_managed_process(execution_lease_token,managed_process_options)):
                yield execution_lease_token
        finally:
            try:
                if execution_lease_token.process_execution_generation is not None:
                    self.measure_resource_usage()
            finally:
                self.release_execution_resources(execution_lease_token)

    def start_managed_process(self,execution_lease_token: ExecutionResourceLeaseToken,managed_process_options: ManagedProcessOptions) -> ManagedProcessSession:
        """Start an authorized process only with verified group limits and an active grant.

        Args:
            execution_lease_token: Unexpired startup and processing reservation.
            managed_process_options: Adapter-owned program and pipe configuration.
        """
        with self.resource_budget_lock:
            if (self._resource_shutdown_event.is_set() or not self._process_group_controller
                or not execution_lease_token.execution_resource_request.is_process_required
                or not self._active_cpu_limit_percent or not self._active_memory_limit_bytes
                or self._resource_leases_by_id.get(execution_lease_token.resource_lease_id) is not execution_lease_token):
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_CONTROL_UNAVAILABLE)
            # A timer may have retired an idle session after admission. Charge a fresh launch.
            replacement_startup_bytes=execution_lease_token.execution_resource_request.replacement_startup_bytes
            if replacement_startup_bytes and execution_lease_token.process_execution_generation is not None:
                replacement_admission_result=self.update_execution_reservation(execution_lease_token,
                    execution_lease_token.execution_resource_request.requested_growth_bytes+replacement_startup_bytes)
                if replacement_admission_result.admission_action_kind!="admit":
                    raise AstroPhotoError(ApplicationErrorCode.RESOURCE_LIMIT_EXCEEDED)
            process_execution_generation=next(self._resource_sequence_counter)
            execution_lease_token.process_execution_generation=process_execution_generation
            execution_lease_token.baseline_private_bytes=0
        try:
            managed_process_session = self._process_group_controller.start_managed_process(process_execution_generation,managed_process_options)
            execution_owner_key = execution_lease_token.execution_resource_request.execution_owner_key
            program_file_stem = Path(managed_process_options.program_command_arguments[0]).stem.casefold()
            software_display_name = {"siril-cli": "Siril", "siril": "Siril", "pixinsight": "PixInsight", "rc-astro": "RC Astro"}.get(program_file_stem)
            self.runtime_resource_registry.record_resource_change(execution_owner_key,execution_lease_token.resource_lease_id,"create",
                {"resource_kind":"process","allocated_bytes":None,"process_execution_generation":process_execution_generation,
                 "software":software_display_name, "workload":execution_lease_token.execution_resource_request.resource_workload_kind})
            self.runtime_resource_registry.update_process_state(process_execution_generation,execution_owner_key,execution_lease_token.resource_lease_id,"busy")
            return managed_process_session
        except OSError as process_creation_error:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_CONTROL_UNAVAILABLE) from process_creation_error

    def register_reclaimable_cache(
        self, cache_owner_key: str,cache_usage_callback: Callable[[],int],resource_release_callback: Callable[[bool],int],
    ) -> Callable[[],None]:
        """Register only memory cache owners, never disk cleanup.

        Args:
            cache_owner_key: Runtime-unique cache role.
            cache_usage_callback: Currently retained bytes.
            resource_release_callback: Evict the oldest idle entries and report references removed.
        """
        cache_owner_binding=ReclaimableCacheBinding(cache_usage_callback,resource_release_callback)
        with self.resource_budget_lock:
            self._cache_owners_by_key[cache_owner_key]=cache_owner_binding

        def remove_cache_binding() -> None:
            """Avoid unregistering a newer owner after a library switch."""
            with self.resource_budget_lock:
                if self._cache_owners_by_key.get(cache_owner_key) is cache_owner_binding:
                    del self._cache_owners_by_key[cache_owner_key]

        return remove_cache_binding

    def register_idle_session(self,session_owner_key: str,idle_session_provider: IdleSessionProvider) -> Callable[[],None]:
        """Ask the owner for a generation and an atomic non-blocking release action.

        Args:
            session_owner_key: Software or worker pool identity.
            idle_session_provider: Snapshot of the current session and close callback.
        """
        with self.resource_budget_lock:
            self._session_providers_by_key[session_owner_key]=idle_session_provider

        def remove_session_binding() -> None:
            """Unregister just the original reclamation owner."""
            with self.resource_budget_lock:
                if self._session_providers_by_key.get(session_owner_key) is idle_session_provider:
                    del self._session_providers_by_key[session_owner_key]

        return remove_session_binding

    @contextmanager
    def open_reclaimable_worker(self,execution_lease_token:ExecutionResourceLeaseToken,managed_worker_session:ManagedProcessSession)->Iterator[None]:
        """Register only the pre-write interval of one exclusive import or archive computation.

        Args:
            execution_lease_token: Current approved lease for this job.
            managed_worker_session: Dedicated child after its decode grant.

        Yields:
            Permission to wait for the next message, never to publish a file.
        """
        process_execution_generation=managed_worker_session.process_execution_generation
        with self.resource_budget_lock:
            if (self._resource_leases_by_id.get(execution_lease_token.resource_lease_id) is not execution_lease_token or
                execution_lease_token.process_execution_generation!=process_execution_generation or
                execution_lease_token.execution_resource_request.resource_workload_kind not in ("import","archive")):
                raise RuntimeError("Unsafe worker recovery scope")
        reclaimable_worker_state=ReclaimableWorkerState(managed_worker_session)
        with self._worker_reclamation_lock:
            if process_execution_generation in self._reclaimable_workers_by_generation:
                raise RuntimeError("Worker already in use")
            self._reclaimable_workers_by_generation[process_execution_generation]=reclaimable_worker_state
        try:
            yield
        finally:
            with self._worker_reclamation_lock:
                self._reclaimable_workers_by_generation.pop(process_execution_generation,None)
        if reclaimable_worker_state.cancellation_start_time is not None:
            raise AstroPhotoError(ApplicationErrorCode.RESOURCE_LIMIT_EXCEEDED)

    def _request_worker_release(self)->str:
        """Withdraw input first. Stop one still-owned blocked computation only after grace."""
        with self._worker_reclamation_lock:
            with self.resource_budget_lock:
                if (not self.runtime_resource_preferences.is_automatic_reclamation_enabled or not self._is_sample_valid or
                    self._runtime_pressure_state.current_pressure_level!="critical"):
                    return "pressure_changed"
            for process_execution_generation,reclaimable_worker_state in self._reclaimable_workers_by_generation.items():
                managed_worker_session=reclaimable_worker_state.managed_worker_session
                if (managed_worker_session.process_execution_generation!=process_execution_generation or
                    managed_worker_session.read_exit_status() is not None or reclaimable_worker_state.is_worker_terminated):
                    continue
                if reclaimable_worker_state.cancellation_start_time is None:
                    reclaimable_worker_state.cancellation_start_time=time.monotonic()
                    # The child can now only exit on EOF at the next grant boundary.
                    managed_worker_session.process_input_stream.close()
                    return "exit_requested"
                if time.monotonic()-reclaimable_worker_state.cancellation_start_time<WORKER_EXIT_TIMEOUT_SECONDS:
                    return "exiting"
                managed_worker_session.stop_process_tree()
                reclaimable_worker_state.is_worker_terminated=True
                return "worker_stopped"
        return "no_safe_worker"

    def release_idle_resources(self,*,is_manual_request: bool=True) -> ResourceReleaseReceipt:
        """Merge concurrent cleanup requests and remeasure after each owner runs.

        Args:
            is_manual_request: Manual cleanup does not escalate into forced cancellation.
        """
        if not self._reclamation_access_lock.acquire(blocking=False):
            with self._reclamation_access_lock:
                if self._resource_release_receipt:
                    return self._resource_release_receipt
            return ResourceReleaseReceipt(evicted_cache_bytes=0,closed_session_count=0,skipped_reasons=["busy"],status=self.read_resource_status())
        try:
            with self.resource_budget_lock:
                reclaimable_cache_bindings=tuple(self._cache_owners_by_key.values())
                idle_session_providers=tuple(self._session_providers_by_key.values())
            evicted_cache_bytes=0
            closed_session_count=0
            skipped_release_reasons=[]
            for cache_owner_binding in reclaimable_cache_bindings:
                if not is_manual_request and (not self.runtime_resource_preferences.is_automatic_reclamation_enabled or not self._has_resource_pressure()):
                    break
                try:
                    evicted_cache_bytes+=cache_owner_binding.resource_release_callback(is_manual_request)
                except (OSError,RuntimeError):
                    skipped_release_reasons.append("cache_busy")
                self.measure_resource_usage()
                if evicted_cache_bytes and not is_manual_request:
                    break
            for idle_session_provider in idle_session_providers:
                if not is_manual_request and (evicted_cache_bytes or closed_session_count):
                    break
                if not is_manual_request and (not self.runtime_resource_preferences.is_automatic_reclamation_enabled or not self._has_resource_pressure()
                    or (self._runtime_pressure_state.current_pressure_level in ("normal","trim_cache") and not self._runtime_pressure_state.is_compute_paused)):
                    break
                try:
                    idle_session_snapshot=idle_session_provider()
                    if not idle_session_snapshot:
                        continue
                    expected_session_generation,try_close_idle_session=idle_session_snapshot
                    if try_close_idle_session(expected_session_generation):
                        closed_session_count+=1
                    else:
                        skipped_release_reasons.append("session_busy")
                except (OSError,RuntimeError):
                    skipped_release_reasons.append("close_failed")
                self.measure_resource_usage()
            if (not is_manual_request and not evicted_cache_bytes and not closed_session_count and self._is_sample_valid
                and self._runtime_pressure_state.current_pressure_level=="critical" and self.runtime_resource_preferences.is_automatic_reclamation_enabled):
                skipped_release_reasons.append(self._request_worker_release())
                self.measure_resource_usage()
            if not (evicted_cache_bytes or closed_session_count or skipped_release_reasons):
                skipped_release_reasons.append("no_idle_resources")
            self._resource_release_receipt=ResourceReleaseReceipt(evicted_cache_bytes=evicted_cache_bytes,closed_session_count=closed_session_count,
                skipped_reasons=skipped_release_reasons,status=self.read_resource_status())
            return self._resource_release_receipt
        finally:
            self._reclamation_access_lock.release()

    def stop_resource_admission(self) -> None:
        """Wake all queued callers before draining the application."""
        with self.resource_budget_lock:
            self._resource_shutdown_event.set()
            self.resource_budget_lock.notify_all()

    def close_resource_manager(self) -> None:
        """Release native limits only after software and file owners have shut down."""
        self.stop_resource_admission()
        if self._resource_monitor_thread:
            self._resource_monitor_thread.join()
        self.compute_worker_pool.close_storage_workers()
        if self._process_group_controller:
            self._process_group_controller.close_resource_groups()
        with self.resource_budget_lock:
            self._cache_owners_by_key.clear()
            self._session_providers_by_key.clear()
        self.runtime_resource_registry.close_resource_registry()
