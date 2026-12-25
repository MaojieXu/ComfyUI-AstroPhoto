"""Exercise ordered application release stages and retryable failure handling."""

import asyncio
from types import SimpleNamespace

import pytest

from astrophoto.app import AstroPhotoApplication


def build_release_probe(failure_stage_name: str | None):
    """Build an application instance whose resources record release stages.

    Args:
        failure_stage_name: Release stage that raises once, or None for full success.

    Returns:
        Application instance and mutable release observation state.
    """
    recorded_release_events: list[str] = []
    scheduled_failure_stages = [failure_stage_name] if failure_stage_name is not None else []
    release_observation_state = {"is_root_released": False}

    def process_release_stage(stage_operation_name: str, release_stage_callback) -> None:
        """Record one release stage and fail it once when scheduled.

        Args:
            stage_operation_name: Release stage identifier used in diagnostics.
            release_stage_callback: Callback performing the actual resource release.
        """
        recorded_release_events.append(stage_operation_name)
        if stage_operation_name in scheduled_failure_stages:
            scheduled_failure_stages.remove(stage_operation_name)
            raise OSError("private release path")
        release_stage_callback()

    def mark_root_lock_released() -> None:
        """Record that the library root lock was released."""
        release_observation_state["is_root_released"] = True

    async def wait_for_active_library_leases() -> None:
        """Wait for active library leases to drain."""

    async def wait_for_media_workers() -> None:
        """Wait for active media workers to drain."""

    host_application_instance = object.__new__(AstroPhotoApplication)
    host_application_instance.software_registry_service = SimpleNamespace(
        shutdown_software_programs=lambda: process_release_stage("shutdown_software", lambda: None)
    )
    host_application_instance.library_storage_manager = SimpleNamespace(
        stop_accepting_library_requests=lambda: None,
        wait_for_active_library_leases=wait_for_active_library_leases,
        close_library_database_engines=lambda: process_release_stage("close_database", lambda: None),
        release_library_root_lock=lambda: process_release_stage("release_root", mark_root_lock_released),
    )
    host_application_instance.media_operation_runner = SimpleNamespace(
        stop_media_admission=lambda: None,
        wait_for_workers=wait_for_media_workers,
    )
    host_application_instance.workflow_router_service = None
    host_application_instance.mcp_listener_controller = None
    host_application_instance._canvas_result_cache = SimpleNamespace(
        close_canvas_cache=lambda: process_release_stage("close_canvas_cache", lambda: None)
    )
    host_application_instance._runtime_log_handler = SimpleNamespace(close=lambda: process_release_stage("close_session", lambda: None))
    host_application_instance._is_application_started = True
    host_application_instance._is_stopping_requests = False
    host_application_instance._active_operation_count = 0
    host_application_instance._idle_activity_event = asyncio.Event()
    host_application_instance._idle_activity_event.set()
    host_application_instance._application_lifecycle_lock = asyncio.Lock()
    host_application_instance.application_runtime_context = SimpleNamespace(
        application_runtime_identifier="unit-runtime-identifier"
    )
    release_observation_state["recorded_events"] = recorded_release_events
    return host_application_instance, release_observation_state


@pytest.mark.parametrize(
    "failure_stage_name",
    ["shutdown_software", "close_canvas_cache", "close_database", "close_session", "release_root"],
)
def test_application_close_stage_failure_preserves_resources_for_retry(failure_stage_name, capsys):
    expected_release_stages = [
        "shutdown_software",
        "close_canvas_cache",
        "close_database",
        "close_session",
        "release_root",
    ]
    failed_stage_position = expected_release_stages.index(failure_stage_name)
    host_application_instance, release_observation_state = build_release_probe(failure_stage_name)
    cache_resource_reference = host_application_instance._canvas_result_cache
    log_resource_reference = host_application_instance._runtime_log_handler

    async def run_close_retry() -> None:
        """Exercise one failed close and a successful retry on the same instance."""
        with pytest.raises(OSError, match="private release path"):
            await host_application_instance.close_application_lifecycle()
        first_diagnostic_output = capsys.readouterr().err
        assert f"stage={failure_stage_name}" in first_diagnostic_output
        assert host_application_instance.application_runtime_context.application_runtime_identifier in first_diagnostic_output
        assert "OSError" in first_diagnostic_output
        assert "private release path" not in first_diagnostic_output
        assert release_observation_state["recorded_events"] == expected_release_stages[: failed_stage_position + 1]
        assert release_observation_state["is_root_released"] is False
        assert (host_application_instance._canvas_result_cache is cache_resource_reference) == (
            failed_stage_position <= expected_release_stages.index("close_canvas_cache")
        )
        assert (host_application_instance._runtime_log_handler is log_resource_reference) == (
            failed_stage_position <= expected_release_stages.index("close_session")
        )
        await host_application_instance.close_application_lifecycle()

    asyncio.run(run_close_retry())
    assert release_observation_state["is_root_released"] is True
    assert host_application_instance._canvas_result_cache is None
    assert host_application_instance._runtime_log_handler is None
    assert host_application_instance._is_application_started is False
    assert release_observation_state["recorded_events"][-1] == "release_root"
    assert release_observation_state["recorded_events"].count("close_database") == (
        2 if failed_stage_position >= expected_release_stages.index("close_database") else 1
    )


def test_application_close_without_cache_closes_database_before_root():
    host_application_instance, release_observation_state = build_release_probe(None)
    host_application_instance._canvas_result_cache = None
    host_application_instance._runtime_log_handler = None

    asyncio.run(host_application_instance.close_application_lifecycle())

    assert release_observation_state["recorded_events"] == [
        "shutdown_software",
        "close_database",
        "release_root",
    ]
    assert release_observation_state["is_root_released"] is True
    assert host_application_instance._is_application_started is False
