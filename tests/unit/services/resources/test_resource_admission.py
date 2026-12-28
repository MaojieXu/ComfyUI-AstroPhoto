"""Prove cross-owner reservations, stable recovery and independent cache release."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import pytest

from astrophoto.core.config.preferences import RuntimeResourcePreferences
from astrophoto.core.resource_budget import ExecutionResourceRequest, ResourceBudgetSnapshot, evaluate_resource_request
from astrophoto.core.resource_lifecycle import register_runtime_resource
from astrophoto.schemas.resources import ResourceDetailsQueryModel
from astrophoto.services.resources.manager import RuntimeResourceManager
from astrophoto.services.resources.pressure import ResourcePressureState

_MIB_IN_BYTES = 1024**2


def test_resource_lifecycle_retains_active_reader():
    """Retire a buffer only after the last borrower returns, even with tracing disabled."""
    resource_manager_instance = RuntimeResourceManager(
        RuntimeResourcePreferences(memory_limit_bytes=64 * _MIB_IN_BYTES, minimum_system_free_bytes=0),
        is_sampling_enabled=False,
    )
    resource_manager_instance.record_usage_snapshot(500 * _MIB_IN_BYTES, 500 * _MIB_IN_BYTES, {}, 0)
    runtime_resource_registry = resource_manager_instance.runtime_resource_registry
    try:
        with resource_manager_instance.open_execution_scope(ExecutionResourceRequest("operation:23", "import", 32)):
            buffer_resource_token = register_runtime_resource("memory", 32)
            resource_details_query = ResourceDetailsQueryModel(view="memory", resource_id=buffer_resource_token.runtime_resource_id)
            with buffer_resource_token.open_resource_borrow():
                buffer_resource_token.record_resource_change("release")
                resource_details_page = runtime_resource_registry.read_resource_details(resource_details_query)
                retained_buffer_record, = resource_details_page.runtime_resource_items
                assert retained_buffer_record["resource_state"] == "retiring"
                assert retained_buffer_record["readers"][0]["operation_id"] == 23
            assert not runtime_resource_registry.read_resource_details(resource_details_query).runtime_resource_items
    finally:
        resource_manager_instance.close_resource_manager()


def test_resource_budget_defers_second_request():
    """Keep a 64 MiB pool from promising two overlapping 40 MiB grants."""
    resource_manager_instance=RuntimeResourceManager(RuntimeResourcePreferences(memory_limit_bytes=64*_MIB_IN_BYTES,minimum_system_free_bytes=0),is_sampling_enabled=False)
    resource_manager_instance.record_usage_snapshot(500*_MIB_IN_BYTES,500*_MIB_IN_BYTES,{},0)
    initial_resource_request=ExecutionResourceRequest("operation:1","import",40*_MIB_IN_BYTES)
    first_resource_lease=resource_manager_instance.acquire_execution_resources(initial_resource_request)
    waiter_started_event=Event()
    with ThreadPoolExecutor(max_workers=1) as resource_test_pool:
        next_request_future=resource_test_pool.submit(resource_manager_instance.acquire_execution_resources,
                                                       replace(initial_resource_request,execution_owner_key="node:1"),waiter_started_event.set)
        try:
            assert waiter_started_event.wait(2)
            with resource_manager_instance.resource_budget_lock:
                assert resource_manager_instance.resource_budget_lock.wait_for(
                    lambda:resource_manager_instance.read_resource_status().waiting_task_count==1,timeout=2
                )
            waiting_usage_snapshot=resource_manager_instance.read_resource_status()
            assert waiting_usage_snapshot.resource_wait_entries[0].memory_deficit_bytes==16*_MIB_IN_BYTES
        finally:
            resource_manager_instance.release_execution_resources(first_resource_lease)
        next_resource_lease=next_request_future.result(timeout=2)
    resource_manager_instance.release_execution_resources(first_resource_lease)
    assert resource_manager_instance.read_resource_status().reserved_growth_bytes==40*_MIB_IN_BYTES
    resource_manager_instance.release_execution_resources(next_resource_lease)
    assert resource_manager_instance.read_resource_status().reserved_growth_bytes==0
    resource_manager_instance.close_resource_manager()


def test_approved_growth_is_not_charged_twice():
    """Only the not-yet-measured part of the same generation's grant is outstanding."""
    resource_manager_instance=RuntimeResourceManager(RuntimeResourcePreferences(memory_limit_bytes=100,minimum_system_free_bytes=0),is_sampling_enabled=False)
    resource_manager_instance.record_usage_snapshot(500,500,{4:12,5:25},0)
    with resource_manager_instance.open_execution_scope(ExecutionResourceRequest("one","node",30),process_execution_generation=4):
        for measured_process_bytes in (12,42):
            resource_manager_instance.record_usage_snapshot(500,500,{4:measured_process_bytes,5:25},0)
            current_usage_snapshot=resource_manager_instance.read_resource_status()
            assert current_usage_snapshot.managed_memory_bytes+current_usage_snapshot.reserved_growth_bytes==67
            additional_resource_request=ExecutionResourceRequest("two","node",33,requested_cpu_slots=0)
            with resource_manager_instance.open_execution_scope(additional_resource_request):
                assert resource_manager_instance.read_resource_status().waiting_task_count==0
            with pytest.raises(InterruptedError):
                resource_manager_instance.acquire_execution_resources(
                    replace(additional_resource_request,requested_growth_bytes=34),_cancel_waiting_request
                )
            assert not resource_manager_instance.read_resource_status().resource_wait_entries
    resource_manager_instance.close_resource_manager()


def _cancel_waiting_request() -> None:
    """Represent cancellation on an admission checkpoint."""
    raise InterruptedError


def test_system_headroom_and_cpu_block_dispatch_independently():
    """Protect physical, commit and CPU limits and reject work that can never fit."""
    resource_budget_snapshot=ResourceBudgetSnapshot(100,4,37,30,100,100,2,1)
    computation_resource_request=ExecutionResourceRequest("node:7","node",33)
    assert evaluate_resource_request(resource_budget_snapshot,computation_resource_request).admission_action_kind=="admit"
    assert evaluate_resource_request(resource_budget_snapshot,replace(computation_resource_request,requested_growth_bytes=34)).memory_deficit_bytes==1
    assert evaluate_resource_request(resource_budget_snapshot,replace(computation_resource_request,requested_growth_bytes=101)).admission_action_kind=="reject"
    for budget_field_changes,expected_reason_code in [
        ({"available_commit_bytes":20},"system_memory"),({"available_physical_bytes":30},"system_memory"),
        ({"occupied_cpu_slots":2},"cpu_capacity"),({"available_physical_bytes":None},"sample_unavailable"),
    ]:
        assert evaluate_resource_request(replace(resource_budget_snapshot,**budget_field_changes),computation_resource_request).admission_reason_code==expected_reason_code


def test_pressure_recovery_requires_consecutive_valid_samples():
    """Do not resume work on a noisy or missing memory observation."""
    runtime_pressure_state=ResourcePressureState()
    for pressure_usage_percent,expected_level_name in [(55,"normal"),(60,"trim_cache"),(70,"close_idle"),(80,"pause_background"),(90,"pause_compute"),(95,"critical")]:
        runtime_pressure_state.record_pressure_sample(pressure_usage_percent,True)
        assert runtime_pressure_state.current_pressure_level==expected_level_name
    for pressure_usage_percent in (68,72,69,None,68,72,69):
        runtime_pressure_state.record_pressure_sample(pressure_usage_percent,True)
        assert runtime_pressure_state.is_compute_paused
    runtime_pressure_state.record_pressure_sample(69,True)
    assert not runtime_pressure_state.is_compute_paused and not runtime_pressure_state.is_background_paused
    runtime_pressure_state.record_pressure_sample(10,False)
    assert runtime_pressure_state.is_compute_paused
