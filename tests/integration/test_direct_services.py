"""The shared host service keeps one lease, one instance identity and one error vocabulary."""

import asyncio
import errno
from threading import Event

import pytest
from filelock import Timeout

from astrophoto.core.config import AppConfig
from astrophoto.core.errors import StorageError
from astrophoto.equipment.devices.schemas import CreateDevice, DeviceDetail
from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
from astrophoto.host.services import HostServices

URL = "http://127.0.0.1:8188"


@pytest.fixture
def host(tmp_path):
    runtime = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime)
    runtime.storage.equipment.create_equipment(
        CreateDevice(equipment_type="camera", name="Camera", product_name="Model"))
    try:
        yield runtime
    finally:
        runtime.lifecycle.close()


def test_binding_reports_the_live_instance(host):
    services = HostServices(host, URL)
    instance = host.storage.workspaces.instance_id

    async def exercise():
        snapshot = await services.binding()
        assert snapshot == {"base_url": URL, "registered": True, "phase": "ready", "storage_instance_id": instance}
        host.lifecycle.close()
        closed = await services.binding()
        assert closed["phase"] == "closed" and closed["storage_instance_id"] is None

    asyncio.run(exercise())


def test_invoke_rejects_another_instance(host):
    services = HostServices(host, URL)

    async def exercise():
        with pytest.raises(StorageError) as failure:
            await services.equipment.resolve("11111111-1111-4111-8111-111111111111", "equipment", "Camera")
        assert failure.value.code == "TARGET_INSTANCE_MISMATCH"
        assert (failure.value.diagnostic.stage, failure.value.diagnostic.reason_code) == (
            "authorize_runtime_binding", "runtime_binding_rejected")

    asyncio.run(exercise())


def test_invoke_reports_a_closed_library(host):
    services = HostServices(host, URL)
    instance = host.storage.workspaces.instance_id
    host.lifecycle.close()

    async def exercise():
        with pytest.raises(StorageError) as failure:
            await services.equipment.resolve(instance, "equipment", "Camera")
        assert failure.value.code == "STORAGE_NOT_OPEN"
        assert (failure.value.diagnostic.stage, failure.value.diagnostic.reason_code) == (
            "require_storage", "storage_not_open")

    asyncio.run(exercise())


def test_invoke_normalizes_shared_failures(host):
    services = HostServices(host, URL)
    instance = host.storage.workspaces.instance_id

    def lock_timeout(_storage):
        raise Timeout("/tmp/astrophoto.lock")

    def disk_full(_storage):
        raise OSError(errno.ENOSPC, "no space left")

    def unexpected(_storage):
        raise ValueError("driver defect")

    async def exercise():
        with pytest.raises(StorageError) as busy:
            await services._invoke(instance, lock_timeout, response_model=None)
        assert busy.value.code == "STORAGE_BUSY"
        assert (busy.value.diagnostic.stage, busy.value.diagnostic.reason_code) == ("lock_active_root", "store_lock_held")
        with pytest.raises(StorageError) as space:
            await services._invoke(instance, disk_full, response_model=None)
        assert space.value.code == "INSUFFICIENT_DISK_SPACE"
        assert isinstance(space.value.__cause__, OSError)
        with pytest.raises(ValueError, match="driver defect"):
            await services._invoke(instance, unexpected, response_model=None)

    asyncio.run(exercise())


def test_invoke_keeps_the_declared_output_and_extra_keys(host):
    services = HostServices(host, URL)
    instance = host.storage.workspaces.instance_id

    def work(storage):
        return {**storage.equipment.resolve_name("Camera"), "extra_field": True}

    async def exercise():
        result = await services._invoke(instance, work, response_model=DeviceDetail)
        assert isinstance(result, dict) and "usage_summary" in result
        assert result["name"] == "Camera" and result["extra_field"] is True

    asyncio.run(exercise())


def test_cancelled_waiter_keeps_the_lease_until_the_query_finishes(host, monkeypatch):
    services = HostServices(host, URL)
    storage = host.storage
    instance = storage.workspaces.instance_id
    resolve_name = storage.equipment.resolve_name
    entered = Event()
    release = Event()

    def pause_read(name):
        entered.set()
        assert release.wait(10), "the test did not resume the equipment read"
        return resolve_name(name)

    monkeypatch.setattr(storage.equipment, "resolve_name", pause_read)

    async def exercise():
        reading = asyncio.create_task(services.equipment.resolve(instance, "equipment", "Camera"))
        assert await asyncio.to_thread(entered.wait, 5)
        reading.cancel()
        with pytest.raises(asyncio.CancelledError):
            await reading
        closing = asyncio.create_task(asyncio.to_thread(host.lifecycle.close))
        try:
            async with asyncio.timeout(5):
                while host.lifecycle.phase == "ready":
                    await asyncio.sleep(0)
            assert host.lifecycle.phase == "closing"
            assert not (await asyncio.wait({closing}, timeout=0.5))[0], "storage closed while the query was paused"
        finally:
            release.set()
            await closing

    asyncio.run(exercise())
