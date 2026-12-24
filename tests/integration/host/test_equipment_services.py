"""Use a real temporary storage binding without publishing any operations."""

import asyncio
from threading import Event

import pytest
from sqlalchemy import event

from astrophoto.core.concurrency import run_blocking_work
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.equipment import EquipmentCreate, EquipmentListInput
from astrophoto.schemas.equipment_common import DeleteInput
from astrophoto.schemas.equipment_setup import SetupCreate, SetupListInput
from astrophoto.services import LibraryServiceRegistry


def test_default_services_share_verified_binding_and_restart_invalidates_confirmation(make_app):
    async def exercise():
        first = make_app()
        await first.start()
        try:
            with first.storage.acquire_library_service_binding() as binding:
                services = binding.active_library_services
                assert isinstance(services, LibraryServiceRegistry)
                devices, setups = services.equipment_device_service, services.equipment_setup_service
                identity = binding.library_instance_identifier
                assert devices.database_transaction_manager is setups.database_transaction_manager
                assert devices.equipment_token_codec is setups.equipment_token_codec
                assert devices.equipment_token_codec.runtime_instance_identifier == first.runtime.runtime_id
                assert (
                    devices.database_transaction_manager.library_instance_id
                    == devices.equipment_token_codec.library_instance_identifier
                    == identity
                )
                page = devices.list_equipment_profiles(EquipmentListInput())
                groups = setups.list_setup_profiles(SetupListInput())
                assert page.items == groups.items == []
                assert page.next_cursor is groups.next_cursor is None
                created = devices.create_equipment_profile(
                    EquipmentCreate(name="Main", product_name="ASI2600", equipment_type="camera")
                ).confirmed_write_result
                impact = devices.read_equipment_deletion_impact(created.id)
                old_delete = DeleteInput(expected_version=impact.row_version, confirmation=impact.confirmation)
                other = devices.create_equipment_profile(
                    EquipmentCreate(name="Backup", product_name="ASI2600", equipment_type="camera")
                ).confirmed_write_result
                group = setups.create_setup_profile(SetupCreate(name="Night", camera_id=other.id)).confirmed_write_result
        finally:
            await first.close()

        second = make_app()
        await second.start()
        try:
            with second.storage.acquire_library_service_binding() as reopened:
                assert reopened.library_instance_identifier == identity
                with pytest.raises(AstroPhotoError) as caught:
                    reopened.active_library_services.equipment_device_service.delete_equipment_profile(created.id, old_delete)
                assert caught.value.details == {"reason": "confirmation_invalid"}
                assert reopened.active_library_services.equipment_device_service.get_equipment_profile(created.id) == created
                assert reopened.active_library_services.equipment_setup_service.get_setup_profile(group.id) == group
        finally:
            await second.close()

    asyncio.run(exercise())


def test_shutdown_waits_for_equipment_writer_then_reopens_same_data(make_app):
    async def exercise():
        app = make_app()
        await app.start()
        entered, release, exited = Event(), Event(), Event()
        closing = None
        with app.storage.acquire_library_service_binding() as initial:
            engine = initial.active_library_services.equipment_device_service.database_transaction_manager._database_write_engine

        def pause(conn):
            entered.set()
            assert release.wait(5)

        def write():
            with app.storage.acquire_library_service_binding() as current:
                try:
                    return current.active_library_services.equipment_device_service.create_equipment_profile(
                        EquipmentCreate(name="Main", product_name="ASI2600", equipment_type="camera")
                    )
                finally:
                    exited.set()

        def read():
            with app.storage.acquire_library_service_binding() as reader:
                assert (
                    reader.active_library_services is initial.active_library_services
                    and reader.library_instance_identifier == initial.library_instance_identifier
                )
                return reader.active_library_services.equipment_device_service.list_equipment_profiles(EquipmentListInput())

        event.listen(engine, "commit", pause)
        task = asyncio.create_task(run_blocking_work(write))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            assert (await asyncio.wait_for(run_blocking_work(read), 3)).total == 0
            closing = asyncio.create_task(app.close())
            await asyncio.sleep(0)
            assert app.stopping and not closing.done() and not exited.is_set()
            with pytest.raises(AstroPhotoError) as denied, app.storage.acquire_library_service_binding():
                pytest.fail("Storage accepted a lease during shutdown")
            assert denied.value.code is ApplicationErrorCode.STORAGE_NOT_OPEN
        finally:
            release.set()
            try:
                receipt = await asyncio.wait_for(task, 5)
            finally:
                event.remove(engine, "commit", pause)
                await asyncio.wait_for(closing if closing is not None else app.close(), 5)
        assert exited.is_set() and app.storage.library_lifecycle_status == "closed"

        reopened = make_app()
        await reopened.start()
        try:
            with reopened.storage.acquire_library_service_binding() as binding:
                assert binding.library_instance_identifier == initial.library_instance_identifier
                assert (
                    binding.active_library_services.equipment_device_service.get_equipment_profile(receipt.confirmed_write_result.id)
                    == receipt.confirmed_write_result
                )
        finally:
            await reopened.close()

    asyncio.run(exercise())
