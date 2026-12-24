import asyncio
import json
from contextlib import closing, contextmanager
from threading import Event
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from tests.support.http import Count, client_for
from tests.support.logging import read_session_snapshot

from astrophoto.api.dependencies import Scope
from astrophoto.api.middleware.security import AccessPolicy
from astrophoto.api.router import BASE, JsonRoute, register_routes
from astrophoto.core.concurrency import run_blocking_work
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.exceptions import OperationFailureEvidence, WriteUnconfirmedError
from astrophoto.core.logging import configure_runtime_logging
from astrophoto.runtime import Runtime
from astrophoto.storage.library.runtime import LibraryServiceBinding


def test_unopened_storage_and_lease_release_on_service_error():
    active = []
    storage = None

    @contextmanager
    def lease():
        active.append(storage)
        try:
            yield storage
        finally:
            active.pop()

    def probe(ctx, call):
        if ctx.storage:
            raise OSError("internal path")
        return Count(count=len(active))

    async def exercise():
        nonlocal storage
        routes = [
            JsonRoute(method="GET", path="/" + scope.value, scope=scope, policy=AccessPolicy.PUBLIC, action=probe, response_model=Count)
            for scope in Scope
        ]
        async with client_for(*routes, runtime=Runtime("id", True, lease)) as client:
            assert (await (await client.get(BASE + "/runtime")).json())["count"] == 0
            assert (await (await client.get(BASE + "/optional")).json())["count"] == 1
            assert (await client.get(BASE + "/storage")).status == 503
            storage = LibraryServiceBinding("first", object())
            failed = await client.get(BASE + "/storage")
            assert failed.status == 500 and "internal path" not in await failed.text()
            assert not active

    asyncio.run(exercise())


def test_cancelled_server_task_observes_late_write_failure_once(tmp_path):
    entered, release = Event(), Event()
    events = []

    @contextmanager
    def lease():
        try:
            yield LibraryServiceBinding("instance", object())
        finally:
            events.append("released")

    def save(ctx, call):
        events.append(ctx.request_id)
        entered.set()
        assert release.wait(5)
        raise WriteUnconfirmedError(
            details={"secret": "private"}, diagnostic=OperationFailureEvidence("commit_database", "commit_outcome_unknown")
        )

    async def exercise():
        table = web.RouteTableDef()
        route = JsonRoute(method="POST", path="/write", action=save, policy=AccessPolicy.PUBLIC, response_model=Count)
        register_routes(table, Runtime("id", True, lease), [route])
        handler = asyncio.create_task(table[0].handler(make_mocked_request("POST", BASE + "/write")))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            handler.cancel()
            await asyncio.sleep(0)
            assert handler.cancelling() and not handler.done()
            assert len(events) == 1
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await handler

    settings = RuntimeAppSettings(data_home=tmp_path)
    with closing(configure_runtime_logging(settings, str(uuid4()))) as log:
        asyncio.run(exercise())
        raw = read_session_snapshot(log)[1]
    assert events == [events[0], "released"] and b"private" not in raw
    failure, request = [json.loads(line) for line in raw.splitlines()]
    assert failure["event_name"] == "http.worker_failed"
    assert failure["attributes"]["error_code"] == "WRITE_UNCONFIRMED"
    assert request["attributes"]["outcome"] == "cancelled"
    assert failure["attributes"]["request_id"] == request["attributes"]["request_id"] == events[0]


@pytest.mark.parametrize("asynchronous", [False, True])
def test_cancelled_waiter_never_releases_an_active_worker(asynchronous):
    entered, release, exited, completed = Event(), Event(), Event(), Event()
    early_release = []

    @contextmanager
    def lease():
        try:
            yield LibraryServiceBinding("instance", object())
        finally:
            early_release.append(not completed.is_set())
            exited.set()

    def work(ctx, call):
        entered.set()
        assert release.wait(5)
        completed.set()
        return Count(count=1)

    async def async_work(ctx, call):
        return await run_blocking_work(lambda: work(ctx, call))

    async def exercise():
        route = JsonRoute(
            method="GET", path="/worker", action=async_work if asynchronous else work, policy=AccessPolicy.PUBLIC, response_model=Count
        )
        async with client_for(route, runtime=Runtime("id", True, lease)) as client:
            task = asyncio.ensure_future(client.get(BASE + "/worker"))
            try:
                assert await asyncio.to_thread(entered.wait, 3)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert not exited.is_set()
            finally:
                release.set()
            assert await asyncio.to_thread(exited.wait, 3)
            assert early_release == [False]

    asyncio.run(exercise())
