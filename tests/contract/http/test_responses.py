import asyncio
import json
from contextlib import closing, contextmanager
from uuid import UUID, uuid4

import pytest
from aiohttp import ClientPayloadError, ClientSession, TraceConfig, web
from pydantic import Field, field_validator
from pydantic_core import PydanticCustomError
from tests.support.http import Count, client_for
from tests.support.logging import read_session_snapshot

from astrophoto.api.dependencies import Scope
from astrophoto.api.middleware.security import AccessPolicy
from astrophoto.api.router import BASE, JsonRoute, NativeRoute
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, OperationFailureEvidence, WriteUnconfirmedError
from astrophoto.core.logging import configure_runtime_logging
from astrophoto.core.receipts import CommittedWriteReceipt
from astrophoto.runtime import Runtime
from astrophoto.schemas.common import InputModel, OutputModel, QueryModel
from astrophoto.storage.library.runtime import LibraryServiceBinding


class PublicResult(OutputModel):
    name: str = Field(serialization_alias="displayName")
    optional: str | None = None


def test_native_http_error_keeps_status_but_not_private_text():
    async def reject(request, ctx, reply):
        raise web.HTTPBadRequest(text="internal path")

    async def exercise():
        route = NativeRoute(method="POST", path="/raw", policy=AccessPolicy.LOCAL, action=reject)
        async with client_for(route) as client:
            response = await client.post(BASE + "/raw")
            assert response.status == 400
            assert response.headers["X-AstroPhoto-Error-Code"] == "INVALID_REQUEST"
            assert "internal path" not in await response.text()

    asyncio.run(exercise())


def test_success_models_status_and_request_id():
    def create(ctx, call):
        return {"name": "M31", "secret": "internal", "request_id": "forged"}

    async def exercise():
        routes = [
            JsonRoute(method="POST", path="/create", action=create, status=201, policy=AccessPolicy.LOCAL, response_model=PublicResult),
            JsonRoute(
                method="POST",
                path="/start",
                action=lambda *_: Count(count=1),
                status=lambda result: 202 if result["count"] else 200,
                policy=AccessPolicy.LOCAL,
                response_model=Count,
            ),
            JsonRoute(method="DELETE", path="/delete", action=lambda *_: None, status=204, policy=AccessPolicy.LOCAL, response_model=None),
        ]
        async with client_for(*routes) as client:
            created = await client.post(BASE + "/create")
            assert created.status == 201 and created.content_type == "application/json"
            request_id = created.headers["X-Request-ID"]
            assert UUID(request_id) and created.headers["Cache-Control"] == "no-store"
            assert await created.json() == {"displayName": "M31", "request_id": request_id}
            assert (await client.post(BASE + "/start")).status == 202
            deleted = await client.delete(BASE + "/delete")
            assert deleted.status == 204 and await deleted.read() == b""
            assert deleted.headers["X-Request-ID"] != request_id

    asyncio.run(exercise())


def test_invalid_producer_output_and_confirmed_write_have_distinct_errors():
    attempts = []

    def save(ctx, call):
        attempts.append(ctx.request_id)
        return CommittedWriteReceipt({"count": "private-producer-value"}, {"operation_id": "op-1", "secret": "private"})

    async def exercise():
        routes = [
            JsonRoute(method="POST", path="/save", action=save, policy=AccessPolicy.LOCAL, response_model=Count),
            JsonRoute(
                method="GET",
                path="/read",
                action=lambda *_: {"count": "private-producer-value"},
                policy=AccessPolicy.LOCAL,
                response_model=Count,
            ),
        ]
        async with client_for(*routes) as client:
            for method, path, status, code in [("POST", "/save", 409, "WRITE_UNCONFIRMED"), ("GET", "/read", 500, "INTERNAL_ERROR")]:
                response = await client.request(method, BASE + path)
                body = await response.json()
                assert response.status == status and body["error"]["code"] == code
                assert body["request_id"] == response.headers["X-Request-ID"]
                assert "private" not in str(body["error"])
                if method == "POST":
                    assert (body["error"]["stage"], body["error"]["reason_code"]) == ("serialize_response", "receipt_invalid")
                    assert attempts == [body["request_id"]]
                    assert body["error"]["details"] == {"operation_id": "op-1"}

    asyncio.run(exercise())


def test_native_binary_stream_and_websocket_headers():
    async def download(request, ctx, reply):
        response = web.StreamResponse()
        await reply.prepare(request, response)
        await response.write(b"\x00\xff")
        await response.write_eof()
        return response

    async def socket(request, ctx, reply):
        ws = web.WebSocketResponse()
        await reply.prepare(request, ws)
        await ws.send_str(ctx.request_id)
        await ws.close()
        return ws

    async def fail(request, ctx, reply):
        raise AstroPhotoError(ApplicationErrorCode.DATABASE_BUSY, diagnostic=OperationFailureEvidence("query", "locked"))

    async def exercise():
        routes = [
            NativeRoute(method="GET", path="/file", action=download, policy=AccessPolicy.LOCAL),
            NativeRoute(method="GET", path="/socket", action=socket, policy=AccessPolicy.CANVAS_SOCKET),
            NativeRoute(method="GET", path="/fail", action=fail, policy=AccessPolicy.LOCAL),
        ]
        async with client_for(*routes) as client:
            response = await client.get(BASE + "/file")
            assert UUID(response.headers["X-Request-ID"]) and await response.read() == b"\x00\xff"
            assert (await client.get(BASE + "/socket")).status == 403
            handshake = []
            trace = TraceConfig()

            async def capture(session, context, params):
                handshake.append((params.response.status, params.response.headers["X-Request-ID"]))

            trace.on_request_end.append(capture)
            async with ClientSession(trace_configs=[trace]) as session:
                async with session.ws_connect(client.make_url(BASE + "/socket"), origin=str(client.make_url("/").origin())) as ws:
                    message = await ws.receive_str()
                    assert UUID(message) and handshake == [(101, message)]
            error = await client.get(BASE + "/fail")
            assert error.status == 423
            assert error.headers["X-AstroPhoto-Error-Code"] == "DATABASE_BUSY"
            assert error.headers["X-AstroPhoto-Failure-Stage"] == "query"
            assert error.headers["X-AstroPhoto-Failure-Reason"] == "locked"
            assert (await error.json())["request_id"] == error.headers["X-Request-ID"]

    asyncio.run(exercise())


def test_database_commit_unknown_and_rejected_have_distinct_receipts():
    attempts = []

    def save(ctx, call):
        """Inject a commit outcome into the request."""
        attempts.append(ctx.request_id)
        if len(attempts) == 1:
            raise WriteUnconfirmedError(
                details={"record_id": 7, "secret": "private"},
                diagnostic=OperationFailureEvidence("commit_database", "commit_outcome_unknown"),
            )
        raise AstroPhotoError(ApplicationErrorCode.DATABASE_BUSY, diagnostic=OperationFailureEvidence("commit_database", "postgres_error"))

    async def exercise():
        """Check the HTTP receipts for rejected and ambiguous commits."""
        route = JsonRoute(method="POST", path="/save", action=save, policy=AccessPolicy.LOCAL, response_model=Count)
        async with client_for(route) as client:
            for status, code, reason in [(409, "WRITE_UNCONFIRMED", "commit_outcome_unknown"), (423, "DATABASE_BUSY", "postgres_error")]:
                response = await client.post("/astrophoto/v1/save")
                body = await response.json()
                assert response.status == status and body["request_id"] == response.headers["X-Request-ID"] == attempts[-1]
                error = body["error"]
                assert (error["code"], error["stage"], error["reason_code"]) == (code, "commit_database", reason)
                assert error.get("details") == ({"record_id": 7} if status == 409 else None)
            assert len(attempts) == 2

    asyncio.run(exercise())


def test_wire_validation_field_errors_and_conflicts_are_distinct():
    class Form(InputModel):
        name: str
        gain: int

    class Filters(QueryModel):
        limit: int = 5

    calls = []

    def save(ctx, call):
        calls.append(call.body.name)
        if call.body.name == "copy":
            raise AstroPhotoError(ApplicationErrorCode.REVISION_CONFLICT, details={"reason": "save_as_required", "input": "private"})
        raise AstroPhotoError(
            ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED,
            details={"fields": {"name": "duplicate", "token": "required", "gain": "private"}},
        )

    async def exercise():
        route = JsonRoute(
            method="POST",
            path="/equipment",
            action=save,
            policy=AccessPolicy.EQUIPMENT,
            body_model=Form,
            query_model=Filters,
            response_model=Count,
        )
        async with client_for(route) as client:
            path = "/astrophoto/v1/equipment"
            for query, body in [("", b"{"), ("?limit=1&limit=2", b"{}"), ("?unknown=1", b"{}")]:
                response = await client.post(path + query, headers={"Content-Type": "application/json"}, data=body)
                error = (await response.json())["error"]
                assert response.status == 422 and error["code"] == "INVALID_REQUEST"
                assert "field" not in error["details"]
            response = await client.post(path, json={"name": "used", "gain": 1})
            error = (await response.json())["error"]
            assert response.status == 422 and error["code"] == "EQUIPMENT_VALIDATION_FAILED"
            assert error["details"] == {"fields": {"name": "duplicate"}}
            conflict = await client.post(path, json={"name": "copy", "gain": 2})
            error = (await conflict.json())["error"]
            assert conflict.status == 409 and error["code"] == "REVISION_CONFLICT"
            assert error["details"] == {"reason": "save_as_required"}
            assert calls == ["used", "copy"]

    asyncio.run(exercise())


def test_field_reasons_survive_custom_validators_and_service_rejections():
    class Selection(InputModel):
        name: str
        members: list[str]
        camera_id: str | None = None
        camera_name: str | None = None

        @field_validator("name")
        @classmethod
        def non_blank(cls, name):
            if not name.strip():
                raise PydanticCustomError("required", "private input")
            return name

        @field_validator("members")
        @classmethod
        def unique(cls, members):
            if len(set(members)) != len(members):
                raise PydanticCustomError("duplicate", "private input")
            return members

    def resolve(ctx, call):
        reason = "duplicate_selector" if call.body.camera_id else "missing_equipment"
        raise AstroPhotoError(ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED, details={"fields": {"camera_name": reason}})

    async def exercise():
        route = JsonRoute(
            method="POST",
            path="/selection",
            action=resolve,
            policy=AccessPolicy.EQUIPMENT,
            body_model=Selection,
            response_model=Count,
        )
        async with client_for(route) as client:
            for data, field, reason in [
                ({"name": " ", "members": []}, "name", "required"),
                ({"name": "A", "members": ["a", "a"]}, "members", "duplicate"),
            ]:
                response = await client.post(BASE + "/selection", json=data)
                error = (await response.json())["error"]
                assert response.status == 422 and error["code"] == "INVALID_REQUEST"
                assert error["details"] == {"location": "body", "field": field, "validation_type": reason}
                assert "private input" not in str(error)
            for data, expected in [
                ({"name": "A", "members": [], "camera_name": "B", "camera_id": "1"}, {"camera_name": "duplicate_selector"}),
                ({"name": "A", "members": [], "camera_name": "B"}, {"camera_name": "missing_equipment"}),
            ]:
                response = await client.post(BASE + "/selection", json=data)
                body = await response.json()
                assert response.status == 422 and body["error"]["details"] == {"fields": expected}
                assert "private input" not in str(body)

    asyncio.run(exercise())


def test_partial_stream_failure_closes_transport_without_second_response(tmp_path):
    released = []
    first_read = asyncio.Event()

    @contextmanager
    def lease():
        try:
            yield LibraryServiceBinding("instance", object())
        finally:
            released.append(True)

    async def download(request, ctx, reply):
        stream = web.StreamResponse()
        stream.content_length = 100
        await reply.prepare(request, stream)
        await stream.write(b"first")
        await asyncio.wait_for(first_read.wait(), 3)
        raise OSError("private-filename.fit")

    async def exercise():
        route = NativeRoute(method="GET", path="/file", action=download, policy=AccessPolicy.LOCAL, scope=Scope.STORAGE)
        async with client_for(route, runtime=Runtime("id", True, lease)) as client:
            response = await client.get(BASE + "/file")
            assert response.status == 200
            assert await asyncio.wait_for(response.content.readexactly(5), 3) == b"first"
            first_read.set()
            with pytest.raises(ClientPayloadError):
                await asyncio.wait_for(response.read(), 3)
            return response.headers["X-Request-ID"]

    settings = RuntimeAppSettings(data_home=tmp_path)
    with closing(configure_runtime_logging(settings, str(uuid4()))) as log:
        request_id = asyncio.run(exercise())
        raw = read_session_snapshot(log)[1]
    assert released == [True] and b"private-filename" not in raw
    attrs = json.loads(raw)["attributes"]
    assert (attrs["request_id"], attrs["outcome"], attrs["error_code"]) == (request_id, "failed", "INTERNAL_ERROR")
