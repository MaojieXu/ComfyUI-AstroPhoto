"""Verify failed startup and cancellation against an isolated application lifetime."""

import asyncio
from threading import Event
from unittest.mock import Mock, patch

import pytest

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.mcp.lifecycle import McpListenerController
from astrophoto.nodes import ExternalProgramDefinition, LocalizedTextValue, SoftwareBundleDefinition


@pytest.mark.usefixtures("runtime_without_database")
def test_startup_failure_preserves_unfinished_software_cleanup(tmp_path, capsys):
    """Keep the original startup error and retry only the adapter still holding a session."""
    host_application_instance = AstroPhotoApplication(RuntimeAppSettings(library_root_path=tmp_path), is_trusted_local_host=True)
    first_shutdown_callback = Mock()
    second_shutdown_callback = Mock(side_effect=[OSError("private release path"), None])
    installed_software_bundles = tuple(
        SoftwareBundleDefinition(
            software_bundle_id,
            LocalizedTextValue(software_bundle_id, software_bundle_id),
            LocalizedTextValue("Probe", "Probe"),
            (),
            external_program_definition=ExternalProgramDefinition(
                "https://example.org/", lambda: None, lambda _: ("not_found", None), str, program_shutdown_callback
            ),
        )
        for software_bundle_id, program_shutdown_callback in (("first", first_shutdown_callback), ("second", second_shutdown_callback))
    )
    host_application_instance.software_registry_service.register_software_bundles(installed_software_bundles, ())

    async def verify_cleanup_retry():
        """Reclaim both sessions without repeating a successful external side effect."""
        media_recovery_error = RuntimeError("recovery interrupted")
        with patch("astrophoto.app.recover_startup_operations", side_effect=media_recovery_error):
            with pytest.raises(OSError) as software_cleanup_failure:
                await host_application_instance.start_application_lifecycle()
        assert software_cleanup_failure.value.__cause__ is media_recovery_error
        with host_application_instance.request_application_operation() as is_operation_admitted:
            assert not is_operation_admitted
        await host_application_instance.close_application_lifecycle()
        assert host_application_instance.library_storage_manager.library_lifecycle_status == "closed"

    asyncio.run(verify_cleanup_retry())
    first_shutdown_callback.assert_called_once_with()
    assert second_shutdown_callback.call_count == 2
    fallback_diagnostic_output = capsys.readouterr().err
    assert "stage=shutdown_software" in fallback_diagnostic_output and "private release path" not in fallback_diagnostic_output


@pytest.mark.usefixtures("runtime_without_database")
def test_close_during_recovery_withdraws_admission_even_when_cancelled(tmp_path):
    """Do not expose a node lease or start a listener while a close waits for recovery."""
    mcp_listener_controller = Mock(spec=McpListenerController)
    host_application_instance = AstroPhotoApplication(
        RuntimeAppSettings(library_root_path=tmp_path), is_trusted_local_host=True, mcp_listener_instance=mcp_listener_controller
    )
    recovery_started_event, recovery_release_event = Event(), Event()

    def wait_for_recovery_release(_library_media_runtime):
        """Pause startup before the recovered library can be published.

        Args:
            _library_media_runtime: Private media service under recovery.
        """
        recovery_started_event.set()
        assert recovery_release_event.wait(5)

    async def verify_interrupted_startup():
        """Cancel the caller while the storage worker still owns the startup lock."""
        with patch("astrophoto.app.recover_startup_operations", wait_for_recovery_release):
            application_startup_task = asyncio.create_task(host_application_instance.start_application_lifecycle())
            try:
                assert await asyncio.to_thread(recovery_started_event.wait, 3)
                with host_application_instance.library_storage_manager.request_library_service_binding() as current_library_binding:
                    assert current_library_binding is None
                application_close_task = asyncio.create_task(host_application_instance.close_application_lifecycle())
                await asyncio.sleep(0)
                assert host_application_instance.is_stopping_requests
                application_close_task.cancel()
                await asyncio.sleep(0)
                assert not application_close_task.done()
            finally:
                recovery_release_event.set()
            await application_startup_task
            with pytest.raises(asyncio.CancelledError):
                await application_close_task
        mcp_listener_controller.start_listener_task.assert_not_called()
        assert host_application_instance.library_storage_manager.library_lifecycle_status == "closed"
        assert not (tmp_path / "cache").exists()

    asyncio.run(verify_interrupted_startup())
