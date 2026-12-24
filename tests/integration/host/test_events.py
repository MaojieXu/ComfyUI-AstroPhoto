import asyncio
from functools import partial
from threading import Event

import pytest
from tests.support.probe import Probe, Record

from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.database.connection.transactions import DatabaseChangeScope
from astrophoto.host.events import publish_change


def test_image_import_keeps_library_scope():
    events = []
    publish_change(lambda name, data: events.append(data), "host", "store", DatabaseChangeScope.LIBRARY_IMAGES)
    assert events == [{"scope": "library", "runtime_id": "host", "instance_id": "store", "media_type": "image"}]


def test_rollback_and_commits_during_drain_do_not_dispatch(tmp_path):
    events = []
    send = partial(publish_change, lambda name, data: events.append((name, data)))
    settings = RuntimeAppSettings(data_home=tmp_path)
    app = Application(settings, trusted_local=True, services=Probe, publish_change=send)

    def rollback():
        raise RuntimeError("rollback")

    async def exercise():
        await app.start()
        with app.storage.acquire_library_service_binding() as binding:
            with pytest.raises(RuntimeError, match="rollback"):
                binding.active_library_services.set("aborted", 1, before_commit=rollback)
            assert binding.active_library_services.get() == Record(value="before", row_version=1)
        assert not events
        entered, release = Event(), Event()

        def pause():
            entered.set()
            assert release.wait(5)

        def write():
            with app.storage.acquire_library_service_binding() as current:
                return current.active_library_services.set("committed", 1, before_commit=pause)

        writer = asyncio.create_task(asyncio.to_thread(write))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            assert not events
            app.stop_accepting()
        finally:
            release.set()
        committed = await writer
        await app.close()
        assert not events
        reopened = Application(settings, trusted_local=True, services=Probe, publish_change=send)
        await reopened.start()
        try:
            with reopened.storage.acquire_library_service_binding() as current:
                assert current.active_library_services.get() == committed == Record(value="committed", row_version=2)
                current.active_library_services.set("fresh", 2)
                assert events == [
                    (
                        "astrophoto.resources.changed",
                        {
                            "runtime_id": reopened.runtime.runtime_id,
                            "instance_id": current.library_instance_identifier,
                            "scope": "equipment",
                        },
                    )
                ]
        finally:
            await reopened.close()

    asyncio.run(exercise())
