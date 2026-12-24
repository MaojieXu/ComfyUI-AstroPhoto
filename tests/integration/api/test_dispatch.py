"""Exercise HTTP dispatch, cancellation and request budgets with a local host."""

import asyncio
import errno
from contextlib import contextmanager, nullcontext
from threading import get_ident
from unittest.mock import Mock

import pytest
from aiohttp import StreamReader, web
from aiohttp.test_utils import TestClient, TestServer, make_mocked_request
from sqlalchemy import text
from tests.support.http import Count, client_for

from astrophoto.api.dependencies import Scope
from astrophoto.api.middleware.security import AccessPolicy, CallerKind
from astrophoto.api.request import HTTP_BODY_CHUNK_BYTES, read_json_body
from astrophoto.api.router import BASE, JsonRoute, NativeRoute, register_routes
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.database import DatabaseChangeScope, DatabaseTransactionManager
from astrophoto.runtime import Runtime
from astrophoto.schemas.common import InputModel
from astrophoto.storage.library.runtime import LibraryServiceBinding


class Value(InputModel):
    value: int


@pytest.mark.parametrize("host,limit,expected", [(10, 10, 413), (10, 100, 413), (11, 11, 200), (0, 11, 200), (100, 10, 422), (0, 10, 422)])
def test_smaller_json_budget_applies_to_fixed_and_chunked_body(host, limit, expected):
    calls = []

    def save(ctx, call):
        calls.append(call.body.value)
        return Count(count=1)

    async def chunks():
        yield b'{"value":'
        yield b"1}"

    async def exercise():
        route = JsonRoute(
            method="POST", path="/json", action=save, policy=AccessPolicy.LOCAL, response_model=Count, body_model=Value, body_limit=limit
        )
        async with client_for(route, client_max_size=host) as client:
            for body in (b'{"value":1}', chunks()):
                response = await client.post(BASE + "/json", headers={"Content-Type": "application/json"}, data=body)
                assert response.status == expected
            assert calls == ([1, 1] if expected == 200 else [])

    asyncio.run(exercise())


@pytest.mark.parametrize("errno_value,winerror,expected", [(errno.ENOSPC, None, 507), (errno.EIO, 112, 507), (errno.EIO, None, 500)])
def test_file_error_mapping_preserves_lease_and_never_retries(errno_value, winerror, expected):
    events = []

    @contextmanager
    def lease():
        try:
            yield LibraryServiceBinding("instance", object())
        finally:
            events.append("released")

    def save(ctx, call):
        events.append("write")
        exc = OSError(errno_value, "private-file-path")
        if winerror:
            exc.winerror = winerror
        raise exc

    async def exercise():
        route = JsonRoute(method="POST", path="/write", action=save, policy=AccessPolicy.LOCAL, response_model=Count)
        async with client_for(route, runtime=Runtime("runtime", True, lease)) as client:
            response = await client.post(BASE + "/write")
            body = await response.json()
            assert response.status == expected and "private-file-path" not in str(body)
            assert body["error"]["code"] == ("INSUFFICIENT_DISK_SPACE" if expected == 507 else "INTERNAL_ERROR")
            assert events == ["write", "released"]

    asyncio.run(exercise())


def test_sync_wrapper_cannot_report_success_for_an_unawaited_delete():
    calls = []

    async def remove(ctx, call):
        calls.append("removed")

    async def exercise():
        routes = [
            JsonRoute(method="DELETE", path="/" + name, action=action, policy=AccessPolicy.LOCAL, response_model=None, status=204)
            for name, action in [("wrapped", lambda ctx, call: remove(ctx, call)), ("async", remove)]
        ]
        async with client_for(*routes) as client:
            assert (await client.delete(BASE + "/wrapped")).status == 500
            assert not calls
            assert (await client.delete(BASE + "/async")).status == 204
            assert calls == ["removed"]

    asyncio.run(exercise())


def test_authorization_precedes_json_and_chunked_budget_precedes_action():
    async def exercise():
        calls = []

        def save(ctx, call):
            calls.append((get_ident(), call.body.value))
            return {"count": call.body.value}

        async def chunks():
            yield b'{"value":'
            yield b"  1}"

        route = JsonRoute(
            method="POST",
            path="/save",
            action=save,
            policy=AccessPolicy.LIBRARY,
            caller=CallerKind.AGENT,
            response_model=Count,
            body_model=Value,
            body_required=True,
            body_limit=11,
        )
        agent = {"X-AstroPhoto-Agent": "1", "Content-Type": "application/json"}
        async with client_for(route) as client:
            path = BASE + "/save"
            denied = await client.post(path, data=b"not json")
            assert denied.status == 403
            for data in (chunks(), b'{"value": 1}'):
                response = await client.post(path, headers=agent, data=data)
                assert response.status == 422
                assert (await response.json())["error"]["details"]["validation_type"] == "body_too_large"
            for data, headers in [(b"", agent), (b'{"value":0}', {"X-AstroPhoto-Agent": "1"}), (b"\xff", agent)]:
                response = await client.post(path, headers=headers, data=data)
                assert response.status == 422
            response = await client.post(path, headers=agent, data=b'{"value":1}')
            assert (await response.json())["count"] == 1
            assert len(calls) == 1 and calls[0][0] != get_ident()

    asyncio.run(exercise())


def test_http_write_is_not_replayed_after_committed_receipt_fails(application_database_endpoint, create_sample_table):
    create_sample_table("samples", "value INTEGER", ("SELECT", "INSERT"))
    changes = []

    def save(ctx, call):
        with ctx.storage.active_library_services.open_write_transaction() as tx:
            tx.database_write_session.execute(text("INSERT INTO samples(value) VALUES (:v)"), {"v": call.body.value})
            tx.register_change_scope(DatabaseChangeScope.LIBRARY)
        return CommittedWriteReceipt({"count": "invalid"}, {"record_id": call.body.value})

    async def exercise(db):
        runtime = Runtime("runtime", True, lambda: nullcontext(LibraryServiceBinding("instance", db)))
        route = JsonRoute(
            method="POST",
            path="/samples",
            action=save,
            policy=AccessPolicy.EQUIPMENT,
            body_model=Value,
            response_model=Count,
        )
        async with client_for(route, runtime=runtime) as client:
            url = BASE + "/samples"
            invalid = await client.post(url, json={"value": True})
            assert invalid.status == 422
            error = (await invalid.json())["error"]
            assert error["code"] == "INVALID_REQUEST"
            assert error["details"] == {"field": "value", "location": "body", "validation_type": "int_type"}
            response = await client.post(url, json={"value": 7})
            assert response.status == 409
            error = (await response.json())["error"]
            assert error["code"] == "WRITE_UNCONFIRMED" and error["details"] == {"record_id": 7}

    with DatabaseTransactionManager(
        application_database_endpoint, library_instance_id="first", database_change_listener=changes.append
    ) as db:
        asyncio.run(exercise(db))
        with db.open_read_session() as reader:
            assert reader.scalars(text("SELECT value FROM samples")).all() == [7]
    assert changes == [DatabaseChangeScope.LIBRARY]


def test_async_json_runs_on_loop_and_upload_reads_the_original_stream():
    async def exercise():
        loop = asyncio.get_running_loop()

        async def preview(ctx, call):
            assert asyncio.get_running_loop() is loop
            return Count(count=call.body.value)

        async def upload(request, ctx, reply):
            received = bytearray()
            async for chunk in request.content.iter_chunked(3):
                received.extend(chunk)
            return web.Response(body=received)

        headers = {"Sec-Fetch-Site": "same-origin", "X-AstroPhoto-Local": "1"}
        routes = [
            JsonRoute(method="POST", path="/preview", policy=AccessPolicy.STORAGE, action=preview, body_model=Value, response_model=Count),
            NativeRoute(method="PUT", path="/file", policy=AccessPolicy.DIRECT, action=upload),
        ]
        async with client_for(*routes) as client:
            response = await client.post(BASE + "/preview", json={"value": 3}, headers=headers)
            assert (await response.json())["count"] == 3
            denied = await client.put(BASE + "/file", data=b"abc", headers={**headers, "Authorization": "private"})
            assert denied.status == 403
            response = await client.put(BASE + "/file", data=b"\x00\xffabcdef", headers=headers)
            assert await response.read() == b"\x00\xffabcdef"

    asyncio.run(exercise())


def test_cached_bodies_respect_route_budget_and_do_not_disappear():
    @web.middleware
    async def cache(request, handler):
        await request.read()
        return await handler(request)

    async def chunks():
        yield b'{"value":'
        yield b"11}"

    async def exercise():
        app = web.Application(middlewares=[cache])
        calls = []

        def save(ctx, call):
            calls.append(call.body.value)
            return Count(count=call.body.value)

        routes = [
            JsonRoute(
                method="POST",
                path=f"/budget/{limit}",
                scope=Scope.RUNTIME,
                policy=AccessPolicy.LOCAL,
                action=save,
                body_limit=limit,
                body_model=Value,
                body_required=True,
                response_model=Count,
            )
            for limit in (0, 11)
        ]
        table = web.RouteTableDef()
        register_routes(table, Runtime("test", True), routes)
        app.add_routes(table)
        async with TestClient(TestServer(app)) as client:
            for limit, data in [(0, b"{}"), (11, chunks())]:
                response = await client.post(f"{BASE}/budget/{limit}", data=data, headers={"Content-Type": "application/json"})
                assert response.status == 422
                assert (await response.json())["error"]["details"]["validation_type"] == "body_too_large"
            response = await client.post(BASE + "/budget/11", data=b'{"value":1}', headers={"Content-Type": "application/json"})
            assert response.status == 200 and calls == [1]

    asyncio.run(exercise())


@pytest.mark.parametrize("known_length", [True, False])
def test_body_budget_stops_before_consuming_oversized_buffer(known_length):
    async def exercise():
        """Feed a single oversized buffer with or without a declared length."""
        protocol = Mock()
        protocol._reading_paused = False
        stream = StreamReader(protocol, limit=65536)
        data = b"x" * (1024 * 1024)
        stream.feed_data(data)
        stream.feed_eof()
        headers = {"Content-Type": "application/json"}
        if known_length:
            headers["Content-Length"] = str(len(data))
        request = make_mocked_request("POST", "/test", headers=headers, payload=stream, client_max_size=2 * len(data))
        budget = 1024
        with pytest.raises(AstroPhotoError) as caught:
            await read_json_body(request, budget)
        assert caught.value.details["validation_type"] == "body_too_large"
        consumed = len(data) - len(await stream.read())
        if known_length:
            assert consumed == 0
        else:
            assert budget < consumed <= budget + HTTP_BODY_CHUNK_BYTES

    asyncio.run(exercise())
