"""Protocol boundaries common to the library and equipment route declarations."""

import asyncio
import errno
from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
from uuid import UUID

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from pydantic import ConfigDict
import pytest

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
    if not hasattr(runtime, "lifecycle"):
        runtime.lifecycle = SimpleNamespace(storage_request=lambda: nullcontext(runtime.storage))
    app = web.Application()
    for spec in specs:
        app.router.add_route(spec.method, spec.path, handler(runtime, spec))
    return TestClient(TestServer(app))


def test_storage_reset_waits_for_a_request_that_already_owns_the_runtime(tmp_path, monkeypatch):
    from astrophoto.core.config import AppConfig
    from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    runtime = bootstrap(lambda: True, AppConfig("test", "0.0.1", tmp_path / "data"))
    initialize_storage_runtime(runtime, coordinate=True)
    runtime.trusted_local = True
    started, release = Event(), Event()
    reset = next(spec for spec in storage_routes() if spec.path == "/storage/reset")

    def read(_service, _call):
        started.set()
        assert release.wait(5)
        return {"count": 1}

    async def exercise():
        spec = RouteSpec("GET", "/entry", read, group="library", auth="storage", response_model=Receipt)
        async with client_for(runtime, spec, reset) as client:
            in_flight = asyncio.create_task(client.get("/entry", headers=BROWSER))
            assert await asyncio.to_thread(started.wait, 5)
            pending = asyncio.create_task(client.post("/storage/reset", headers=BROWSER, json={"backup_directory": str(tmp_path)}))
            try:
                async with asyncio.timeout(5):
                    while runtime.lifecycle.phase != "resetting":
                        await asyncio.sleep(0.01)
                assert not pending.done()
                rejected = await client.get("/entry", headers=BROWSER)
                assert rejected.status == 503
            finally:
                release.set()
            assert (await in_flight).status == 200
            assert (await pending).status == 202
            await asyncio.to_thread(runtime.lifecycle.wait)
            assert runtime.lifecycle.status()["reset"]["step"] == "completed"

    try:
        asyncio.run(exercise())
    finally:
        release.set()
        runtime.lifecycle.close()


def test_caller_policy_precedes_typed_body_validation():
    calls = []

    def accept(_service, call):
        calls.append(call.body.value)
        return {"count": call.body.value}

    async def exercise():
        spec = RouteSpec("POST", "/entry", accept, group="library", auth="library", caller="agent",
                         body_model=Value, response_model=Receipt)
        runtime = SimpleNamespace(trusted_local=True, storage=object(), runlog=None)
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
        runtime = SimpleNamespace(trusted_local=True, storage=object(), runlog=None)
        async with client_for(runtime, spec) as client:
            large = await client.post("/entry", data=chunks(), headers={**BROWSER, "Content-Type": "application/json"})
            assert large.status == 422
            assert (await large.json())["error"]["code"] == "INVALID_REQUEST"
            failed = await client.post("/entry", json={"value": 1}, headers=BROWSER)
            receipt = await failed.json()
            assert failed.status == 500
            assert receipt["error"]["code"] == "INTERNAL_STORAGE_ERROR"
            assert receipt["error"]["message"] == "INTERNAL_STORAGE_ERROR"
            assert receipt["error"]["stage"] == "dispatch_handler"
            assert receipt["error"]["reason_code"] == "handler_exception"
            assert UUID(receipt["request_id"])
        assert calls == [1]

    asyncio.run(exercise())


def test_equipment_request_errors_distinguish_wire_encoding_query_path_and_fields():
    def unused(_service, _call):
        raise AssertionError("Invalid input reached the business action")

    spec = RouteSpec("POST", "/entry/{id}", unused, group="equipment", auth="equipment",
                     path_model=IdPath, query_model=Filters, body_model=Value, response_model=Receipt, **INPUT_POLICY)
    runtime = SimpleNamespace(trusted_local=True, storage=object(), runlog=None)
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
    runtime = SimpleNamespace(trusted_local=True, storage=object(), runlog=None)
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
    runtime = SimpleNamespace(trusted_local=False, storage=None, storage_error=failure.code, lifecycle=lifecycle, runlog=None)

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


@pytest.mark.parametrize("winerror", [None, 112])
def test_direct_request_maps_a_full_disk_to_insufficient_space(winerror):
    def full_disk(_lifecycle, _call):
        if winerror is not None:
            error = OSError(errno.EIO, "There is not enough space on the disk")
            error.winerror = winerror
            raise error
        raise OSError(errno.ENOSPC, "No space left on device")

    spec = RouteSpec("GET", "/entry", full_disk, group="library", auth="library",
                     requires_storage=False, response_model=Receipt)
    runtime = SimpleNamespace(trusted_local=True, storage=None, runlog=None)

    async def exercise():
        async with client_for(runtime, spec) as client:
            response = await client.get("/entry", headers=BROWSER)
            assert response.status == 507
            assert (await response.json())["error"]["code"] == "INSUFFICIENT_DISK_SPACE"

    asyncio.run(exercise())


def test_route_input_adapters_report_invalid_types_as_input_errors():
    from astrophoto.api.contract import ExpectedRevision, HostPath
    from astrophoto.core.errors import StorageError

    class Body(InputModel):
        expected_revision: ExpectedRevision
        path: HostPath

    spec = RouteSpec("POST", "/entry", lambda *_args: {"count": 1}, group="library", auth="library",
                     body_model=Body, body_required=True, response_model=Receipt)
    with pytest.raises(StorageError) as failure:
        spec.parse({}, {}, {"expected_revision": "0", "path": "captures"}, agent=False)
    assert failure.value.code == "INVALID_REQUEST"


def test_native_denial_records_the_real_code_and_request_id(tmp_path):
    from time import monotonic, sleep

    from astrophoto.api.dispatch import native_handler, note_native_failure
    from astrophoto.system.log_store import DiagnosticSelector
    from astrophoto.system.runlog import RunLog

    (tmp_path / "runtime/logs").mkdir(parents=True)
    (tmp_path / "runtime/locks").mkdir(parents=True)
    log = RunLog()
    log.attach(tmp_path)
    deadline = monotonic() + 10
    while monotonic() < deadline and not log.capabilities()["available"]:
        sleep(0.02)
    assert log.capabilities()["available"]

    async def deny(request):
        note_native_failure(request, "UNAUTHORIZED_STORAGE_OPERATION", "authorize", "authorize")
        return web.json_response({"error": "UNAUTHORIZED"}, status=403)

    spec = RouteSpec("GET", "/native", deny, group="mcp", auth="public", native=True,
                     requires_storage=False)
    runtime = SimpleNamespace(trusted_local=True, runlog=log, runtime_instance_id=str(UUID(int=7)))
    app = web.Application()
    app.router.add_get("/native", native_handler(runtime, spec))

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.get("/native")
            body = await response.json()
            assert response.status == 403
            assert body["error"]["code"] == "UNAUTHORIZED_STORAGE_OPERATION"
            assert response.headers["X-Request-ID"] == body["request_id"]
            log.flush()
            page = log.get(DiagnosticSelector("request_id", body["request_id"]))
            recorded = [event for event in page.events if event["event_name"] == "http.request"]
            assert recorded[-1]["error_code"] == "UNAUTHORIZED_STORAGE_OPERATION"
            assert recorded[-1]["stage"] == "authorize"
            assert recorded[-1]["outcome"] == "denied"

    try:
        asyncio.run(exercise())
    finally:
        log.close()


def test_canvas_native_failure_adds_evidence_without_changing_body_or_http_status(tmp_path):
    from time import monotonic, sleep

    from astrophoto.api.dispatch import native_handler
    from astrophoto.system.log_store import DiagnosticSelector
    from astrophoto.system.runlog import RunLog
    from astrophoto.workflow.canvas.routes import canvas_routes

    (tmp_path / "runtime/logs").mkdir(parents=True)
    (tmp_path / "runtime/locks").mkdir(parents=True)
    log = RunLog()
    log.attach(tmp_path)
    deadline = monotonic() + 10
    while monotonic() < deadline and not log.capabilities()["available"]:
        sleep(0.02)
    assert log.capabilities()["available"]
    runtime = SimpleNamespace(trusted_local=True, runlog=log, runtime_instance_id=str(UUID(int=7)), storage=None)
    spec = next(item for item in canvas_routes(runtime) if item.path == "/canvas/workflows")
    app = web.Application()
    app.router.add_post(spec.path, native_handler(runtime, spec))

    async def exercise():
        async with TestClient(TestServer(app)) as client:
            response = await client.post(spec.path, headers={"X-AstroPhoto-Local": "1"}, json={"path": "x.json"})
            assert response.status == 400
            assert await response.json() == {"error": {"code": "INVALID_CANVAS_REQUEST"}}
            assert response.headers["X-AstroPhoto-Failure-Stage"] == "validate_canvas_request"
            assert response.headers["X-AstroPhoto-Failure-Reason"] == "validate_input"
            log.flush()
            page = log.get(DiagnosticSelector("request_id", response.headers["X-Request-ID"]))
            failure, = (event for event in page.events if event.get("failure_role") == "primary")
            assert failure["attrs"]["http_status"] == 400
            assert failure["event_id"] == response.headers["X-AstroPhoto-Event-ID"]

    try:
        asyncio.run(exercise())
    finally:
        log.close()
