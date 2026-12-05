"""Protocol boundaries common to the library and equipment route declarations."""

import asyncio
from types import SimpleNamespace
from uuid import UUID

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from pydantic import ConfigDict

from astrophoto.api.contract import IdPath, InputModel, OutputModel, QueryModel, RouteSpec
from astrophoto.api.dispatch import handler
from astrophoto.equipment.http_errors import INPUT_POLICY
from astrophoto.storage.routes import storage_routes


class Value(InputModel):
    value: int


class Receipt(OutputModel):
    count: int


class Filters(QueryModel):
    model_config = ConfigDict(extra="forbid")
    sort: str | None = None


AGENT = {"X-AstroPhoto-Agent": "1"}
BROWSER = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}


def client_for(runtime, *specs):
    app = web.Application()
    for spec in specs:
        app.router.add_route(spec.method, spec.path, handler(runtime, spec))
    return TestClient(TestServer(app))


def test_caller_policy_precedes_typed_body_validation():
    calls = []

    def accept(_service, call):
        calls.append(call.body.value)
        return {"count": call.body.value}

    async def exercise():
        spec = RouteSpec("POST", "/entry", accept, group="library", auth="library", caller="agent",
                         body_model=Value, response_model=Receipt)
        runtime = SimpleNamespace(trusted_local=True, storage=object())
        async with client_for(runtime, spec) as client:
            denied = await client.post("/entry", json={}, headers=BROWSER)
            assert denied.status == 403
            assert (await denied.json())["error"]["code"] == "UNAUTHORIZED_LIBRARY_OPERATION"
            invalid = await client.post("/entry", json={}, headers=AGENT)
            assert invalid.status == 422
            assert (await invalid.json())["error"]["code"] == "INVALID_REQUEST"
            response = await client.post("/entry", json={"value": 4}, headers=AGENT)
            receipt = await response.json()
            assert response.status == 200 and receipt["count"] == 4
            assert UUID(receipt["request_id"])
        assert calls == [4]

    asyncio.run(exercise())


def test_chunked_json_is_limited_before_dispatch_and_output_errors_are_internal():
    calls = []

    def invalid_output(_service, call):
        calls.append(call.body.value)
        return {"count": "17", "internal_trace": "private producer defect"}

    async def chunks():
        yield b'{"value":'
        yield b' ' * 20 + b'1}'

    async def exercise():
        spec = RouteSpec("POST", "/entry", invalid_output, group="library", auth="library",
                         body_model=Value, response_model=Receipt, json_limit=20)
        runtime = SimpleNamespace(trusted_local=True, storage=object())
        async with client_for(runtime, spec) as client:
            large = await client.post("/entry", data=chunks(), headers={**BROWSER, "Content-Type": "application/json"})
            assert large.status == 422
            assert (await large.json())["error"]["code"] == "INVALID_REQUEST"
            failed = await client.post("/entry", json={"value": 1}, headers=BROWSER)
            receipt = await failed.json()
            assert failed.status == 500
            assert receipt["error"] == {"code": "INTERNAL_STORAGE_ERROR", "message": "INTERNAL_STORAGE_ERROR"}
            assert UUID(receipt["request_id"])
        assert calls == [1]

    asyncio.run(exercise())


def test_equipment_request_errors_distinguish_wire_encoding_query_path_and_fields():
    def unused(_service, _call):
        raise AssertionError("Invalid input reached the business action")

    spec = RouteSpec("POST", "/entry/{id}", unused, group="equipment", auth="equipment",
                     path_model=IdPath, query_model=Filters, body_model=Value, response_model=Receipt, **INPUT_POLICY)
    runtime = SimpleNamespace(trusted_local=True, storage=object())
    path = "/entry/12345678-1234-1234-1234-123456789abc"

    async def exercise():
        async with client_for(runtime, spec) as client:
            for query in ("?unknown=1", "?sort=a&sort=b"):
                response = await client.post(path + query, json={"value": 1}, headers=BROWSER)
                assert response.status == 400
                assert (await response.json())["error"]["code"] == "INVALID_REQUEST"
            for target, payload, fields in (
                ("/entry/bad", {"value": 1}, {"id": "invalid_value"}),
                (path, {}, {"value": "required"}),
                (path, {"value": 1, "other": 2}, {"other": "unknown_field"}),
                (path, {"value": True}, {"value": "invalid_value"}),
            ):
                response = await client.post(target, json=payload, headers=BROWSER)
                assert response.status == 422
                error = (await response.json())["error"]
                assert error["code"] == "EQUIPMENT_VALIDATION_FAILED"
                assert error["details"]["fields"] == fields
            # CPython's accelerated JSON parser has its own recursion bound.
            depth = 25_000
            for body in (b'"\xff"', b"[" * depth + b"]" * depth):
                response = await client.post(path, data=body, headers={**BROWSER, "Content-Type": "application/json"})
                assert response.status == 400
                assert (await response.json())["error"]["code"] == "INVALID_REQUEST"

    asyncio.run(exercise())


def test_direct_upload_checks_caller_before_binding_or_consuming_raw_body():
    calls = []

    async def receive(_service, call, request):
        calls.append(call.path.id)
        return {"count": len(await request.content.read())}

    spec = RouteSpec("PUT", "/upload/{id}", receive, group="direct-import", auth="direct",
                     path_model=IdPath, response_model=Receipt, raw=True)
    runtime = SimpleNamespace(trusted_local=True, storage=object())
    entry = "12345678-1234-1234-1234-123456789abc"

    async def exercise():
        async with client_for(runtime, spec) as client:
            denied = await client.put("/upload/bad", data=b"bin", headers={**BROWSER, "Authorization": "test"})
            assert denied.status == 403
            assert (await denied.json())["error"]["code"] == "UNAUTHORIZED_LIBRARY_OPERATION"
            response = await client.put("/upload/" + entry, data=b"bin", headers=BROWSER)
            assert response.status == 200
            assert (await response.json())["count"] == 3
            assert calls == [entry]

    asyncio.run(exercise())


def test_storage_status_and_open_are_available_before_storage_resolves(tmp_path):
    from astrophoto.core.errors import StorageError
    from astrophoto.storage.lifecycle import StorageLifecycle

    desired = {"/storage", "/storage/init", "/storage/open"}
    specs = [spec for spec in storage_routes() if spec.path in desired]
    failure = StorageError("DEV_SCHEMA_RESET_REQUIRED", "Diagnostic from initialization")
    lifecycle = StorageLifecycle(tmp_path / "data", lambda: None, config_error=failure)
    runtime = SimpleNamespace(trusted_local=False, storage=None, storage_error=failure.code, lifecycle=lifecycle)

    async def exercise():
        async with client_for(runtime, *specs) as client:
            limited = await client.get("/storage", headers=BROWSER)
            receipt = await limited.json()
            assert limited.status == 200 and receipt["status"] == "unavailable"
            assert receipt["reason"] == "UNAUTHORIZED_STORAGE_OPERATION"
            assert receipt["capabilities"] == {"write": False, "import": False}
            assert limited.headers["Cache-Control"] == "no-store" and UUID(receipt["request_id"])
            runtime.trusted_local = True
            initial = await client.get("/storage", headers=BROWSER)
            receipt = await initial.json()
            assert initial.status == 200 and receipt["status"] == "not_open"
            diagnosed = await client.post("/storage/open", json={}, headers=BROWSER)
            assert diagnosed.status == 202
            assert (await diagnosed.json())["status"] == "opening"
            await asyncio.to_thread(lifecycle.wait)
            failed = await client.get("/storage", headers=BROWSER)
            receipt = await failed.json()
            assert failed.status == 200 and receipt["status"] == "waiting_user"
            assert receipt["error"]["code"] == failure.code
            assert receipt["next_retry_at"] is not None
            maintenance = await client.post("/storage/init", json={}, headers=BROWSER)
            assert maintenance.status == 503
            assert (await maintenance.json())["error"]["code"] == failure.code

    asyncio.run(exercise())
    lifecycle.close()
