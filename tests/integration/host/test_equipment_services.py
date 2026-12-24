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
from astrophoto.services import Services


def test_default_services_share_verified_binding_and_restart_invalidates_confirmation(make_app):
    async def exercise():
        first = make_app()
        await first.start()
        try:
            with first.storage.acquire() as binding:
                services = binding.services
                assert isinstance(services, Services)
                devices, setups = services.equipment, services.equipment_setups
                identity = binding.instance_id
                assert devices.database is setups.database
                assert devices.tokens is setups.tokens
                assert devices.tokens.runtime_id == first.runtime.runtime_id
                assert devices.database.library_instance_id == devices.tokens.instance_id == identity
                page = devices.list(EquipmentListInput())
                groups = setups.list(SetupListInput())
                assert page.items == groups.items == []
                assert page.next_cursor is groups.next_cursor is None
                created = devices.create(
                    EquipmentCreate(name="Main", product_name="ASI2600", equipment_type="camera")
                ).confirmed_write_result
                impact = devices.deletion_impact(created.id)
                old_delete = DeleteInput(expected_version=impact.row_version, confirmation=impact.confirmation)
                other = devices.create(
                    EquipmentCreate(name="Backup", product_name="ASI2600", equipment_type="camera")
                ).confirmed_write_result
                group = setups.create(SetupCreate(name="Night", camera_id=other.id)).confirmed_write_result
        finally:
            await first.close()

        second = make_app()
        await second.start()
        try:
            with second.storage.acquire() as reopened:
                assert reopened.instance_id == identity
                with pytest.raises(AstroPhotoError) as caught:
                    reopened.services.equipment.delete(created.id, old_delete)
                assert caught.value.details == {"reason": "confirmation_invalid"}
                assert reopened.services.equipment.get(created.id) == created
                assert reopened.services.equipment_setups.get(group.id) == group
        finally:
            await second.close()

    asyncio.run(exercise())


def test_shutdown_waits_for_equipment_writer_then_reopens_same_data(make_app):
    async def exercise():
        app = make_app()
        await app.start()
        entered, release, exited = Event(), Event(), Event()
        closing = None
        with app.storage.acquire() as initial:
            engine = initial.services.equipment.database._database_write_engine

        def pause(conn):
            entered.set()
            assert release.wait(5)

        def write():
            with app.storage.acquire() as current:
                try:
                    return current.services.equipment.create(EquipmentCreate(name="Main", product_name="ASI2600", equipment_type="camera"))
                finally:
                    exited.set()

        def read():
            with app.storage.acquire() as reader:
                assert reader.services is initial.services and reader.instance_id == initial.instance_id
                return reader.services.equipment.list(EquipmentListInput())

        event.listen(engine, "commit", pause)
        task = asyncio.create_task(run_blocking_work(write))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            assert (await asyncio.wait_for(run_blocking_work(read), 3)).total == 0
            closing = asyncio.create_task(app.close())
            await asyncio.sleep(0)
            assert app.stopping and not closing.done() and not exited.is_set()
            with pytest.raises(AstroPhotoError) as denied, app.storage.acquire():
                pytest.fail("Storage accepted a lease during shutdown")
            assert denied.value.code is ApplicationErrorCode.STORAGE_NOT_OPEN
        finally:
            release.set()
            try:
                receipt = await asyncio.wait_for(task, 5)
            finally:
                event.remove(engine, "commit", pause)
                await asyncio.wait_for(closing if closing is not None else app.close(), 5)
        assert exited.is_set() and app.storage.status == "closed"

        reopened = make_app()
        await reopened.start()
        try:
            with reopened.storage.acquire() as binding:
                assert binding.instance_id == initial.instance_id
                assert binding.services.equipment.get(receipt.confirmed_write_result.id) == receipt.confirmed_write_result
        finally:
            await reopened.close()

    asyncio.run(exercise())
