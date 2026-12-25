"""Use a real temporary storage binding without publishing any operations."""

import asyncio
from threading import Event

import pytest
from sqlalchemy import event

from astrophoto.core.concurrency import run_blocking_work
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.equipment import EquipmentListInput, EquipmentProfileCreateInput
from astrophoto.schemas.equipment_common import EquipmentDeletionInput
from astrophoto.schemas.equipment_setup import EquipmentSetupCreateInput, EquipmentSetupListInput
from astrophoto.services import LibraryServiceRegistry


def test_default_services_share_verified_binding_and_restart_invalidates_confirmation(
    host_application_factory,
):
    async def run_shared_binding_scenario():
        """Verify shared service binding identity and restart confirmation invalidation."""
        first_application_instance = host_application_factory()
        await first_application_instance.start_application_lifecycle()
        try:
            with first_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                active_library_services = library_service_binding.active_library_services
                assert isinstance(active_library_services, LibraryServiceRegistry)
                equipment_device_service = active_library_services.equipment_device_service
                equipment_setup_service = active_library_services.equipment_setup_service
                library_instance_identifier = library_service_binding.library_instance_identifier
                assert equipment_device_service.database_transaction_manager is equipment_setup_service.database_transaction_manager
                assert equipment_device_service.equipment_token_codec is equipment_setup_service.equipment_token_codec
                assert (
                    equipment_device_service.equipment_token_codec.runtime_instance_identifier
                    == first_application_instance.application_runtime_context.application_runtime_identifier
                )
                assert (
                    equipment_device_service.database_transaction_manager.library_instance_id
                    == equipment_device_service.equipment_token_codec.library_instance_identifier
                    == library_instance_identifier
                )
                equipment_page_result = equipment_device_service.list_equipment_profiles(EquipmentListInput())
                setup_page_result = equipment_setup_service.list_setup_profiles(EquipmentSetupListInput())
                assert (
                    equipment_page_result.page_item_records
                    == setup_page_result.page_item_records
                    == []
                )
                assert (
                    equipment_page_result.next_page_cursor
                    is setup_page_result.next_page_cursor
                    is None
                )
                created_equipment_record = equipment_device_service.create_equipment_profile(
                    EquipmentProfileCreateInput(
                        equipment_type="camera",
                        name="Main",
                        product_name="ASI2600",
                    )
                ).confirmed_write_result
                deletion_impact_record = equipment_device_service.read_equipment_deletion_impact(
                    created_equipment_record.equipment_profile_identifier
                )
                earlier_delete_request = EquipmentDeletionInput(
                    expected_version=deletion_impact_record.resource_row_version,
                    confirmation=deletion_impact_record.deletion_confirmation_token,
                )
                other_equipment_record = equipment_device_service.create_equipment_profile(
                    EquipmentProfileCreateInput(
                        equipment_type="camera",
                        name="Backup",
                        product_name="ASI2600",
                    )
                ).confirmed_write_result
                created_setup_record = equipment_setup_service.create_setup_profile(
                    EquipmentSetupCreateInput(
                        name="Night",
                        camera_id=other_equipment_record.equipment_profile_identifier,
                    )
                ).confirmed_write_result
        finally:
            await first_application_instance.close_application_lifecycle()

        second_application_instance = host_application_factory()
        await second_application_instance.start_application_lifecycle()
        try:
            with second_application_instance.library_storage_manager.acquire_library_service_binding() as reopened_service_binding:
                assert reopened_service_binding.library_instance_identifier == library_instance_identifier
                with pytest.raises(AstroPhotoError) as raised_resource_error:
                    reopened_service_binding.active_library_services.equipment_device_service.delete_equipment_profile(
                        created_equipment_record.equipment_profile_identifier,
                        earlier_delete_request,
                    )
                assert raised_resource_error.value.public_error_details == {"reason": "confirmation_invalid"}
                assert (
                    reopened_service_binding.active_library_services.equipment_device_service.get_equipment_profile(
                        created_equipment_record.equipment_profile_identifier
                    )
                    == created_equipment_record
                )
                assert (
                    reopened_service_binding.active_library_services.equipment_setup_service.get_setup_profile(
                        created_setup_record.equipment_profile_identifier
                    )
                    == created_setup_record
                )
        finally:
            await second_application_instance.close_application_lifecycle()

    asyncio.run(run_shared_binding_scenario())


def test_shutdown_waits_for_equipment_writer_then_reopens_same_data(host_application_factory):
    async def run_writer_shutdown_scenario():
        """Verify application shutdown waits for one equipment commit before reopening."""
        host_application_instance = host_application_factory()
        await host_application_instance.start_application_lifecycle()
        write_entered_event = Event()
        write_release_event = Event()
        write_exited_event = Event()
        application_closing_task = None
        with host_application_instance.library_storage_manager.acquire_library_service_binding() as initial_service_binding:
            write_database_engine = (
                initial_service_binding.active_library_services.equipment_device_service.database_transaction_manager._database_write_engine
            )

        def wait_before_commit(database_transaction_connection):
            """Pause one equipment commit until the test releases the writer.

            Args:
                database_transaction_connection: SQLAlchemy connection being committed.
            """
            write_entered_event.set()
            assert write_release_event.wait(5)

        def commit_equipment_profile():
            """Create one equipment profile through a fresh storage binding."""
            with host_application_instance.library_storage_manager.acquire_library_service_binding() as current_service_binding:
                try:
                    return current_service_binding.active_library_services.equipment_device_service.create_equipment_profile(
                        EquipmentProfileCreateInput(
                            equipment_type="camera",
                            name="Main",
                            product_name="ASI2600",
                        )
                    )
                finally:
                    write_exited_event.set()

        def read_equipment_profiles():
            """List equipment through a reader binding during the active write."""
            with host_application_instance.library_storage_manager.acquire_library_service_binding() as reader_service_binding:
                assert (
                    reader_service_binding.active_library_services is initial_service_binding.active_library_services
                    and reader_service_binding.library_instance_identifier == initial_service_binding.library_instance_identifier
                )
                return reader_service_binding.active_library_services.equipment_device_service.list_equipment_profiles(EquipmentListInput())

        event.listen(write_database_engine, "commit", wait_before_commit)
        background_write_task = asyncio.create_task(run_blocking_work(commit_equipment_profile))
        try:
            assert await asyncio.to_thread(write_entered_event.wait, 3)
            assert (
                await asyncio.wait_for(run_blocking_work(read_equipment_profiles), 3)
            ).total_item_count == 0
            application_closing_task = asyncio.create_task(host_application_instance.close_application_lifecycle())
            await asyncio.sleep(0)
            assert host_application_instance.is_stopping_requests and not application_closing_task.done() and not write_exited_event.is_set()
            with (
                pytest.raises(AstroPhotoError) as raised_storage_error,
                host_application_instance.library_storage_manager.acquire_library_service_binding(),
            ):
                pytest.fail("Storage accepted a lease during shutdown")
            assert raised_storage_error.value.application_error_code is ApplicationErrorCode.STORAGE_NOT_OPEN
        finally:
            write_release_event.set()
            try:
                confirmed_equipment_result = await asyncio.wait_for(background_write_task, 5)
            finally:
                event.remove(write_database_engine, "commit", wait_before_commit)
                await asyncio.wait_for(
                    application_closing_task
                    if application_closing_task is not None
                    else host_application_instance.close_application_lifecycle(),
                    5,
                )
        assert write_exited_event.is_set() and host_application_instance.library_storage_manager.library_lifecycle_status == "closed"

        reopened_application_instance = host_application_factory()
        await reopened_application_instance.start_application_lifecycle()
        try:
            with reopened_application_instance.library_storage_manager.acquire_library_service_binding() as reopened_service_binding:
                assert reopened_service_binding.library_instance_identifier == initial_service_binding.library_instance_identifier
                assert (
                    reopened_service_binding.active_library_services.equipment_device_service.get_equipment_profile(
                        confirmed_equipment_result.confirmed_write_result.equipment_profile_identifier
                    )
                    == confirmed_equipment_result.confirmed_write_result
                )
        finally:
            await reopened_application_instance.close_application_lifecycle()

    asyncio.run(run_writer_shutdown_scenario())
