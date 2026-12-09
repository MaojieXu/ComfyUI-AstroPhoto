"""Diagnostic routes: authorization, projections, export and browser reports."""

import asyncio
import io
import json
import zipfile
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from astrophoto.api.dispatch import handler
from astrophoto.system import diagnostics, runlog
from astrophoto.system.routes import routes as diagnostic_routes
from astrophoto.system.runlog import RunLog

BROWSER = {"X-AstroPhoto-Local": "1", "Sec-Fetch-Site": "same-origin"}
AGENT = {"X-AstroPhoto-Agent": "1"}


class _Lifecycle:
    def __init__(self, storage=None):
        self.storage = storage

    def storage_request(self):
        from contextlib import nullcontext

        return nullcontext(self.storage)


def _root(tmp_path):
    (tmp_path / "runtime/logs").mkdir(parents=True)
    (tmp_path / "runtime/locks").mkdir(parents=True)
    return tmp_path


def _runtime(tmp_path, *, storage=None):
    runlog = RunLog()
    runlog.attach(_root(tmp_path))
    deadline = __import__("time").monotonic() + 10
    while not runlog.capabilities()["available"] and __import__("time").monotonic() < deadline:
        __import__("time").sleep(0.02)
    runtime = SimpleNamespace(
        runlog=runlog,
        lifecycle=_Lifecycle(storage),
        storage=storage,
        config=SimpleNamespace(extension_id="ComfyUI_AstroPhoto", version="0.0", data_home=tmp_path),
        processing_bundle=None,
        trusted_local=True,
        node_registered=lambda: True,
        routes_registered=True,
        runtime_instance_id=str(uuid4()),
        mcp_route_prefix="/astrophoto-instance/" + uuid4().hex,
        storage_error=None,
    )
    return runtime


def _app(runtime):
    app = web.Application()
    for spec in diagnostic_routes(runtime):
        if spec.group != "diagnostics":
            continue
        app.router.add_route(spec.method, "/astrophoto/v1" + spec.path, handler(runtime, spec))
    return app


def _client(runtime):
    return TestClient(TestServer(_app(runtime)))


def _fail(runtime, **overrides):
    fields = {
        "name": "node.execute", "phase": "finished", "outcome": "failed", "stage": "copy",
        "reason_code": "file_copy_failed", "error_code": "FILE_COPY_FAILED",
        "failure_role": "primary", "source": "host.node",
        "prompt_id": "prompt-1", "node_id": "7", "node_type": "AstroPhotoCollectResult",
    }
    fields.update(overrides)
    event_id = runtime.runlog.record(**fields)
    runtime.runlog.flush()
    return event_id


def test_search_and_detail_expose_one_safe_projection(tmp_path):
    runtime = _runtime(tmp_path)
    event_id = _fail(runtime, operation_id="12345678-1234-1234-1234-123456789abc")

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post("/astrophoto/v1/diagnostics/search", headers=BROWSER, json={})
            assert response.status == 200, await response.text()
            body = await response.json()
            assert [item["event_id"] for item in body["items"]] == [event_id]
            assert body["items"][0]["reason_code"] == "file_copy_failed"
            detail = await client.post("/astrophoto/v1/diagnostics/get", headers=BROWSER,
                                       json={"kind": "prompt_id", "id": "prompt-1", "node_id": "7"})
            assert detail.status == 200, await detail.text()
            payload = await detail.json()
            assert payload["status"] in {"found", "partial"}
            assert payload["events"][0]["ids"]["node_id"] == "7"
            assert "path" not in payload["events"][0]["attrs"]
            missing = await client.post("/astrophoto/v1/diagnostics/get", headers=BROWSER,
                                        json={"kind": "operation_id",
                                              "id": "12345678-1234-1234-1234-123456789abf"})
            assert missing.status == 200
            assert (await missing.json())["status"] in {"no_match", "unverifiable"}

    asyncio.run(exercise())
    runtime.runlog.close()


def test_requests_without_a_same_origin_are_denied(tmp_path):
    runtime = _runtime(tmp_path)
    _fail(runtime)

    async def exercise():
        async with _client(runtime) as client:
            for headers in ({}, {"Sec-Fetch-Site": "cross-site"}, {**AGENT}):
                response = await client.post("/astrophoto/v1/diagnostics/search", headers=headers, json={})
                assert response.status == 403, (headers, response.status)
                body = await response.json()
                assert body["error"]["code"] == "UNAUTHORIZED_STORAGE_OPERATION"
                assert body["request_id"]

    asyncio.run(exercise())
    runtime.runlog.close()


def test_browser_report_is_deduplicated_and_conflicts_with_other_sources(tmp_path):
    runtime = _runtime(tmp_path)
    event_id = str(uuid4())
    report = {"event_id": event_id, "kind": "network_error", "area": "tasks"}

    async def exercise():
        async with _client(runtime) as client:
            first = await client.post("/astrophoto/v1/diagnostics/frontend-errors", headers=BROWSER, json=report)
            assert first.status == 202, await first.text()
            assert (await first.json())["status"] == "accepted"
            duplicate = await client.post("/astrophoto/v1/diagnostics/frontend-errors", headers=BROWSER,
                                          json=report)
            assert duplicate.status == 202, await duplicate.text()
            assert (await duplicate.json())["status"] == "duplicate"
            other = await client.post("/astrophoto/v1/diagnostics/frontend-errors", headers=BROWSER,
                                      json={**report, "area": "assets"})
            assert other.status == 409
            assert (await other.json())["error"]["code"] == "IDEMPOTENCY_CONFLICT"
            rejected = await client.post("/astrophoto/v1/diagnostics/frontend-errors", headers=BROWSER,
                                         json={**report, "http_status": 500})
            assert rejected.status == 422

    asyncio.run(exercise())
    runtime.runlog.close()


def test_browser_report_returns_unavailable_if_queue_cannot_accept(tmp_path, monkeypatch):
    runtime = _runtime(tmp_path)
    monkeypatch.setattr(runlog, "MAX_QUEUE", 0)

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post("/astrophoto/v1/diagnostics/frontend-errors", headers=BROWSER,
                                         json={"event_id": str(uuid4()), "kind": "network_error", "area": "tasks"})
            assert response.status == 503, await response.text()
            assert (await response.json())["error"]["details"]["reason_code"] == "report_queue_full"

    try:
        asyncio.run(exercise())
    finally:
        runtime.runlog.close()


def test_conflicting_concurrent_browser_reports_cannot_both_be_accepted(tmp_path):
    runtime = _runtime(tmp_path)
    event_id = str(uuid4())

    async def exercise():
        async with _client(runtime) as client:
            url = "/astrophoto/v1/diagnostics/frontend-errors"
            first, second = await asyncio.gather(*(
                client.post(url, headers=BROWSER, json={"event_id": event_id, "kind": "network_error", "area": area})
                for area in ("assets", "tasks")
            ))
            assert sorted((first.status, second.status)) == [202, 409]
            duplicate = await client.post(url, headers=BROWSER, json={
                "event_id": event_id, "kind": "network_error", "area": "assets" if first.status == 202 else "tasks",
            })
            assert duplicate.status == 202
            assert (await duplicate.json())["status"] == "duplicate"

    try:
        asyncio.run(exercise())
    finally:
        runtime.runlog.close()


def test_export_requires_matching_raw_flags_and_returns_a_manifest(tmp_path):
    runtime = _runtime(tmp_path)
    from astrophoto.system.log_events import Attachment

    event_id = _fail(runtime, attachment=Attachment("siril_output_tail", "raw C:/Users/Alice/a.fit\n"))
    request = {"selector": {"kind": "event_id", "id": event_id}}

    async def exercise():
        async with _client(runtime) as client:
            unpaired = await client.post("/astrophoto/v1/diagnostics/export", headers=BROWSER,
                                         json={**request, "include_raw_output": True})
            assert unpaired.status == 422
            plain = await client.post("/astrophoto/v1/diagnostics/export", headers=BROWSER, json=request)
            assert plain.status == 200, await plain.text()
            with zipfile.ZipFile(io.BytesIO(await plain.read())) as archive:
                manifest = json.loads(archive.read("manifest.json"))
                assert manifest["raw_output_included"] is False
                assert manifest["event_count"] == 1
                assert not [name for name in archive.namelist() if name.startswith("attachments/")]
                assert "C:/Users/Alice" not in archive.read("events.json").decode()
            raw = await client.post("/astrophoto/v1/diagnostics/export", headers=BROWSER,
                                    json={**request, "include_raw_output": True, "raw_acknowledged": True})
            with zipfile.ZipFile(io.BytesIO(await raw.read())) as archive:
                name = f"attachments/{event_id}.siril-output.txt"
                assert archive.read(name) == b"raw C:/Users/Alice/a.fit\n"
            empty = await client.post("/astrophoto/v1/diagnostics/export", headers=BROWSER,
                                      json={"since": (datetime.now(UTC) - timedelta(days=2)).isoformat()})
            assert empty.status == 422

    asyncio.run(exercise())
    runtime.runlog.close()


def test_search_and_event_detail_continue_from_a_fixed_first_page(tmp_path):
    runtime = _runtime(tmp_path)
    root_event = _fail(runtime)
    related = [_fail(runtime, failure_role="propagated", cause_event_id=root_event) for _ in range(51)]
    other = _fail(runtime)

    async def exercise():
        async with _client(runtime) as client:
            base = "/astrophoto/v1/diagnostics/"
            explicit_since = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
            response = await client.post(base + "search", headers=BROWSER, json={"limit": 1, "since": explicit_since})
            page = await response.json()
            assert page["items"][0]["event_id"] == other
            response = await client.post(base + "search", headers=BROWSER,
                                         json={"limit": 1, "cursor": page["next_cursor"]})
            assert response.status == 200, await response.text()
            assert (await response.json())["items"][0]["event_id"] == root_event
            wrong_time = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
            response = await client.post(base + "search", headers=BROWSER,
                                         json={"limit": 1, "since": wrong_time, "cursor": page["next_cursor"]})
            assert response.status == 422

            selector = {"kind": "event_id", "id": root_event}
            first = await client.post(base + "get", headers=BROWSER, json=selector)
            page = await first.json()
            assert len(page["events"]) == 50
            late = _fail(runtime, failure_role="propagated", cause_event_id=root_event)
            second = await client.post(base + "get", headers=BROWSER,
                                       json={**selector, "cursor": page["next_cursor"]})
            assert second.status == 200, await second.text()
            remaining = await second.json()
            assert [item["event_id"] for item in remaining["events"]] == related[-2:]
            assert remaining["next_cursor"] is None

            response = await client.post(base + "export", headers=BROWSER, json={"selector": selector})
            assert response.status == 200, await response.text()
            with zipfile.ZipFile(io.BytesIO(await response.read())) as archive:
                exported = json.loads(archive.read("events.json"))
                assert [item["event_id"] for item in exported] == [root_event, *related, late]

    try:
        asyncio.run(exercise())
    finally:
        runtime.runlog.close()


def test_window_export_rejects_instead_of_silently_truncating(tmp_path, monkeypatch):
    runtime = _runtime(tmp_path)
    monkeypatch.setattr(diagnostics, "EXPORT_EVENTS", 2)
    for _ in range(3):
        _fail(runtime)

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post("/astrophoto/v1/diagnostics/export", headers=BROWSER, json={})
            assert response.status == 413, await response.text()
            assert (await response.json())["error"]["code"] == "DIAGNOSTICS_TOO_LARGE"

    try:
        asyncio.run(exercise())
    finally:
        runtime.runlog.close()


def test_export_marks_missing_receipt_even_when_the_business_store_is_open(tmp_path):
    storage = SimpleNamespace(db=SimpleNamespace(session=lambda: nullcontext(SimpleNamespace(get=lambda *_: None))))
    runtime = _runtime(tmp_path, storage=storage)
    operation_id = str(uuid4())
    _fail(runtime, operation_id=operation_id)

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post("/astrophoto/v1/diagnostics/export", headers=BROWSER,
                                         json={"selector": {"kind": "operation_id", "id": operation_id}})
            assert response.status == 200, await response.text()
            with zipfile.ZipFile(io.BytesIO(await response.read())) as archive:
                assert json.loads(archive.read("tasks.json")) == []
                assert {"code": "receipt_unavailable", "id_kind": "operation_id", "id": operation_id} in (
                    json.loads(archive.read("manifest.json"))["evidence_notes"])

    try:
        asyncio.run(exercise())
    finally:
        runtime.runlog.close()


def test_queries_report_unavailable_when_the_store_is_not_attached(tmp_path):
    runtime = _runtime(tmp_path)
    runtime.runlog.detach()

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post("/astrophoto/v1/diagnostics/search", headers=BROWSER, json={})
            assert response.status == 503
            body = await response.json()
            assert body["error"]["code"] == "DIAGNOSTICS_UNAVAILABLE"
            assert body["error"]["details"]["reason_code"] == "store_not_attached"

    asyncio.run(exercise())
    runtime.runlog.close()


def test_business_task_receipt_is_read_over_the_short_lease(tmp_path):
    operation_id = "12345678-1234-1234-1234-123456789abc"
    record = SimpleNamespace(id=operation_id,
                             receipt={"processed": 2, "total": 2, "copied": 1, "failed": 1,
                                      "finished_ns": 2_000_000_000},
                             kind="import", phase="failed", error="FILE_COPY_FAILED",
                             created_ns=1_000_000_000)
    runtime = _runtime(tmp_path, storage=None)
    _fail(runtime, operation_id=operation_id)

    class _Session:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def get(self, model, key):
            return record if key == operation_id else None

    class _Db:
        def session(self):
            return _Session()

    runtime.lifecycle = _Lifecycle(SimpleNamespace(db=_Db()))

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post("/astrophoto/v1/diagnostics/get", headers=BROWSER,
                                         json={"kind": "operation_id", "id": operation_id})
            body = await response.json()
            assert body["operation"]["phase"] == "failed"
            assert body["operation"]["counts"] == {"processed": 2, "total": 2, "copied": 1, "failed": 1}

    asyncio.run(exercise())
    runtime.runlog.close()


def test_frontend_report_rate_limit_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "REPORT_PER_AREA", 1)
    runtime = _runtime(tmp_path)

    async def exercise():
        async with _client(runtime) as client:
            first = {"event_id": str(uuid4()), "kind": "component_error", "area": "nodes"}
            assert (await client.post("/astrophoto/v1/diagnostics/frontend-errors", headers=BROWSER,
                                      json=first)).status == 202
            second = {**first, "event_id": str(uuid4())}
            limited = await client.post("/astrophoto/v1/diagnostics/frontend-errors", headers=BROWSER,
                                        json=second)
            assert limited.status == 429
            assert (await limited.json())["error"]["code"] == "DIAGNOSTICS_REPORT_RATE_LIMITED"

    asyncio.run(exercise())
    runtime.runlog.close()


def test_invalid_range_is_rejected_with_a_safe_reason(tmp_path):
    runtime = _runtime(tmp_path)

    async def exercise():
        async with _client(runtime) as client:
            future = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
            response = await client.post("/astrophoto/v1/diagnostics/search", headers=BROWSER,
                                         json={"until": future})
            assert response.status == 422
            assert (await response.json())["error"]["code"] == "INVALID_REQUEST"
            too_long = (datetime.now(UTC) - timedelta(days=20)).isoformat()
            response = await client.post("/astrophoto/v1/diagnostics/search", headers=BROWSER,
                                         json={"since": too_long})
            assert response.status == 422

    asyncio.run(exercise())
    runtime.runlog.close()


def test_export_records_are_not_written_for_quiet_success(tmp_path):
    runtime = _runtime(tmp_path)
    _fail(runtime)

    async def exercise():
        async with _client(runtime) as client:
            await client.post("/astrophoto/v1/diagnostics/search", headers=BROWSER, json={})
            await client.post("/astrophoto/v1/diagnostics/search", headers=BROWSER, json={})
            body = (await (await client.post("/astrophoto/v1/diagnostics/search", headers=BROWSER,
                                             json={})).json())
            assert len(body["items"]) == 1

    asyncio.run(exercise())
    runtime.runlog.close()
