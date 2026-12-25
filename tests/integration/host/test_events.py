"""Exercise host event publication and post-commit delivery behavior."""

import asyncio
from functools import partial
from threading import Event

import pytest
from tests.support.probe import IsolatedProbeService, ProbeRecordOutput

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.database.connection.transactions import DatabaseChangeScope
from astrophoto.host.events import publish_resource_change


def test_image_import_keeps_library_scope():
    published_event_payloads = []
    publish_resource_change(
        lambda event_name_text, event_payload_record: published_event_payloads.append(event_payload_record),
        "host",
        "store",
        DatabaseChangeScope.LIBRARY_IMAGES,
    )
    assert published_event_payloads == [{"scope": "library", "runtime_id": "host", "instance_id": "store", "media_type": "image"}]


def test_rollback_and_commits_during_drain_do_not_dispatch(tmp_path):
    published_event_payloads = []
    host_event_sender = partial(
        publish_resource_change,
        lambda event_name_text, event_payload_record: published_event_payloads.append((event_name_text, event_payload_record)),
    )
    runtime_application_settings = RuntimeAppSettings(library_root_path=tmp_path)
    host_application_instance = AstroPhotoApplication(
        runtime_application_settings,
        is_trusted_local_host=True,
        library_services_factory=IsolatedProbeService,
        change_publication_callback=host_event_sender,
    )

    def request_write_rollback():
        """Raise a simulated rollback during the active write transaction."""
        raise RuntimeError("rollback")

    async def run_drain_scenario():
        """Exercise rollback, active drain, and post-commit event delivery."""
        await host_application_instance.start_application_lifecycle()
        with host_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
            with pytest.raises(RuntimeError, match="rollback"):
                library_service_binding.active_library_services.update_probe_record(
                    "aborted",
                    1,
                    before_commit_callback=request_write_rollback,
                )
            assert library_service_binding.active_library_services.read_probe_record() == ProbeRecordOutput(
                value="before",
                row_version=1,
            )
        assert not published_event_payloads
        write_entered_event, write_release_event = Event(), Event()

        def wait_before_commit():
            """Pause one commit until the test releases the active writer."""
            write_entered_event.set()
            assert write_release_event.wait(5)

        def commit_probe_update():
            """Run one probe update through a fresh storage binding."""
            with host_application_instance.library_storage_manager.acquire_library_service_binding() as current_library_binding:
                return current_library_binding.active_library_services.update_probe_record(
                    "committed",
                    1,
                    before_commit_callback=wait_before_commit,
                )

        background_write_task = asyncio.create_task(asyncio.to_thread(commit_probe_update))
        try:
            assert await asyncio.to_thread(write_entered_event.wait, 3)
            assert not published_event_payloads
            host_application_instance.stop_accepting_application_requests()
        finally:
            write_release_event.set()
        committed_probe_record = await background_write_task
        await host_application_instance.close_application_lifecycle()
        assert not published_event_payloads
        reopened_application_instance = AstroPhotoApplication(
            runtime_application_settings,
            is_trusted_local_host=True,
            library_services_factory=IsolatedProbeService,
            change_publication_callback=host_event_sender,
        )
        await reopened_application_instance.start_application_lifecycle()
        try:
            with reopened_application_instance.library_storage_manager.acquire_library_service_binding() as current_library_binding:
                assert (
                    current_library_binding.active_library_services.read_probe_record()
                    == committed_probe_record
                    == ProbeRecordOutput(
                        value="committed",
                        row_version=2,
                    )
                )
                current_library_binding.active_library_services.update_probe_record("fresh", 2)
                assert published_event_payloads == [
                    (
                        "astrophoto.resources.changed",
                        {
                            "runtime_id": reopened_application_instance.application_runtime_context.application_runtime_identifier,
                            "instance_id": current_library_binding.library_instance_identifier,
                            "scope": "equipment",
                        },
                    )
                ]
        finally:
            await reopened_application_instance.close_application_lifecycle()

    asyncio.run(run_drain_scenario())
