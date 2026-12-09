"""Diagnostic routes: authorization, projections, export and browser reports."""

import asyncio
import errno
import io
import json
import zipfile
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from time import monotonic, sleep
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
            notification = await client.post("/astrophoto/v1/diagnostics/notifications", headers={**AGENT},
                                             json={"event_id": str(uuid4()), "kind": "info", "area": "app"})
            assert notification.status == 403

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


def test_notification_is_recorded_once_and_found_by_run_and_scope(tmp_path):
    runtime = _runtime(tmp_path)
    event_id = str(uuid4())
    operation_id = str(uuid4())
    report = {"event_id": event_id, "generation": runtime.runlog.notification_generation(),
              "kind": "error", "area": "tasks", "operation_id": operation_id,
              "error_code": "FILE_COPY_FAILED", "stage": "copy", "reason_code": "file_copy_failed"}

    async def exercise():
        async with _client(runtime) as client:
            first = await client.post("/astrophoto/v1/diagnostics/notifications", headers=BROWSER, json=report)
            assert first.status == 202, await first.text()
            assert (await first.json())["status"] == "accepted"
            duplicate = await client.post("/astrophoto/v1/diagnostics/notifications", headers=BROWSER, json=report)
            assert duplicate.status == 202
            assert (await duplicate.json())["status"] == "duplicate"
            conflict = await client.post("/astrophoto/v1/diagnostics/notifications", headers=BROWSER,
                                         json={**report, "area": "storage"})
            assert conflict.status == 409
            assert (await conflict.json())["error"]["code"] == "IDEMPOTENCY_CONFLICT"
            changed = await client.post("/astrophoto/v1/diagnostics/notifications", headers=BROWSER,
                                        json={**report, "operation_id": str(uuid4())})
            assert changed.status == 409
            assert (await changed.json())["error"]["code"] == "IDEMPOTENCY_CONFLICT"
            rejected = await client.post("/astrophoto/v1/diagnostics/notifications", headers=BROWSER,
                                         json={**report, "kind": "fatal"})
            assert rejected.status == 422

            runtime.runlog.flush()
            notifications = await client.post("/astrophoto/v1/diagnostics/search", headers=BROWSER,
                                              json={"scope": "notifications"})
            assert notifications.status == 200, await notifications.text()
            items = (await notifications.json())["items"]
            assert [item["event_id"] for item in items] == [event_id]
            assert items[0]["event_name"] == "notification.presented"
            assert items[0]["outcome"] == "succeeded"
            assert items[0]["ids"]["operation_id"] == operation_id

            failures = await client.post("/astrophoto/v1/diagnostics/search", headers=BROWSER, json={})
            assert all(item["event_name"] != "notification.presented" for item in (await failures.json())["items"])

            detail = await client.post("/astrophoto/v1/diagnostics/get", headers=BROWSER,
                                       json={"kind": "operation_id", "id": operation_id})
            assert detail.status == 200, await detail.text()
            events = (await detail.json())["events"]
            assert [event["event_name"] for event in events] == ["notification.presented"]

    asyncio.run(exercise())
    runtime.runlog.close()


def test_notification_replay_after_outage_keeps_time_and_is_fenced_after_reset(tmp_path):
    runtime = _runtime(tmp_path / "initial")
    log = runtime.runlog
    occurred = datetime.now(UTC) - timedelta(minutes=10)
    report = {
        "event_id": str(uuid4()), "generation": log.notification_generation(),
        "kind": "error", "area": "nodes", "occurred_at": occurred.isoformat(),
        "prompt_id": "run-notification-replay", "node_id": "7",
        "error_code": "SOURCE_NOT_FOUND", "stage": "resolve_selection", "reason_code": "selected_files_missing",
    }
    path = "/astrophoto/v1/diagnostics/notifications"

    def attach(root):
        log.attach(root)
        deadline = monotonic() + 10
        while not log.capabilities()["available"] and monotonic() < deadline:
            sleep(0.02)
        assert log.capabilities()["available"]

    async def exercise():
        async with _client(runtime) as client:
            log.detach()
            failed = await client.post(path, headers=BROWSER, json=report)
            assert failed.status == 503, await failed.text()
            attach(tmp_path / "initial")
            assert log.notification_generation() == report["generation"]
            for status in ("accepted", "duplicate"):
                response = await client.post(path, headers=BROWSER, json=report)
                assert response.status == 202, await response.text()
                assert (await response.json())["status"] == status
            log.flush()
            detail = await client.post("/astrophoto/v1/diagnostics/get", headers=BROWSER,
                                       json={"kind": "event_id", "id": report["event_id"]})
            event, = (await detail.json())["events"]
            assert event["occurred_at_ms"] == int(occurred.timestamp() * 1000)
            log.detach()
            attach(_root(tmp_path / "replacement"))
            stale = await client.post(path, headers=BROWSER, json=report)
            assert stale.status == 409, await stale.text()
            assert (await stale.json())["error"]["reason_code"] == "store_changed"
            view = await client.post("/astrophoto/v1/diagnostics/search", headers=BROWSER,
                                     json={"scope": "notifications"})
            assert not (await view.json())["items"]

    try:
        asyncio.run(exercise())
    finally:
        log.close()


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


def test_export_includes_raw_output_and_returns_a_manifest(tmp_path):
    runtime = _runtime(tmp_path)
    from astrophoto.system.log_events import Attachment

    event_id = _fail(runtime, attachment=Attachment("siril_output_tail", "raw C:/Users/Alice/a.fit\n"))
    request = {"selector": {"kind": "event_id", "id": event_id}}

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post("/astrophoto/v1/diagnostics/export", headers=BROWSER, json=request)
            assert response.status == 200, await response.text()
            with zipfile.ZipFile(io.BytesIO(await response.read())) as archive:
                manifest = json.loads(archive.read("manifest.json"))
                assert manifest["raw_output_included"] is True
                assert manifest["event_count"] == 1
                assert "C:/Users/Alice" not in archive.read("events.json").decode()
                name = f"attachments/{event_id}.siril-output.txt"
                assert archive.read(name) == b"raw C:/Users/Alice/a.fit\n"
            empty = await client.post("/astrophoto/v1/diagnostics/export", headers=BROWSER, json={})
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
                assert {item["event_id"] for item in exported if item["scope"] == "related"} == {
                    root_event, *related, other, late,
                }
                assert any(item["scope"] == "time_context" for item in exported)

    try:
        asyncio.run(exercise())
    finally:
        runtime.runlog.close()


def test_export_collects_all_events_without_the_old_limit(tmp_path):
    runtime = _runtime(tmp_path)
    events = [_fail(runtime) for _ in range(55)]

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post("/astrophoto/v1/diagnostics/export", headers=BROWSER,
                                         json={"selector": {"kind": "prompt_id", "id": "prompt-1"}})
            assert response.status == 200, await response.text()
            with zipfile.ZipFile(io.BytesIO(await response.read())) as archive:
                assert {event["event_id"] for event in json.loads(archive.read("events.json"))} == set(events)

    try:
        asyncio.run(exercise())
    finally:
        runtime.runlog.close()


def test_export_includes_full_run_task_and_distinguishes_time_context(tmp_path):
    from astrophoto.system.log_events import Correlation, EventFields, build_event

    runtime = _runtime(tmp_path)
    writer = runtime.runlog
    now = datetime.now(UTC)
    failed_at = now - timedelta(minutes=1)
    operation = str(uuid4())

    def add(prompt, node, when, operation_id=None):
        event = build_event(
            'node.execute', Correlation(writer.runtime_id, prompt_id=prompt, node_id=node, operation_id=operation_id),
            EventFields(outcome='failed', stage='copy', reason_code='file_copy_failed', error_code='FILE_COPY_FAILED',
                        failure_role='primary', source='host.node', node_type='AstroPhotoCollectResult'),
            phase='finished', occurred_at_ms=int(when.timestamp() * 1000))
        assert writer._enqueue(event)
        return event.event_id

    early = add('same-run', '1', now - timedelta(minutes=30))
    failure = add('same-run', '2', failed_at, operation)
    task = add('same-run', '3', failed_at, operation)
    context = add('other-run', '7', now - timedelta(minutes=2))
    outside = add('other-run', '8', now - timedelta(minutes=30))
    writer.flush()

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post('/astrophoto/v1/diagnostics/export', headers=BROWSER,
                                         json={'selector': {'kind': 'prompt_id', 'id': 'same-run', 'node_id': '2',
                                                            'occurred_at': failed_at.isoformat()}})
            assert response.status == 200, await response.text()
            with zipfile.ZipFile(io.BytesIO(await response.read())) as archive:
                events = json.loads(archive.read('events.json'))
                ids = {event['event_id']: event['scope'] for event in events}
                assert ids == {early: 'related', failure: 'related', task: 'related', context: 'time_context'}
                assert outside not in ids
                manifest = json.loads(archive.read('manifest.json'))
                assert manifest['event_count'] == 4
                assert {'code': 'receipt_unavailable', 'id_kind': 'operation_id', 'id': operation} in manifest['evidence_notes']

    try:
        asyncio.run(exercise())
    finally:
        writer.close()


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


def test_export_reports_insufficient_temporary_disk_space(tmp_path, monkeypatch):
    runtime = _runtime(tmp_path)
    event_id = _fail(runtime)

    def disk_full(*_args, **_kwargs):
        raise OSError(errno.ENOSPC, 'No space for diagnostic archive')

    monkeypatch.setattr(diagnostics.tempfile, 'TemporaryFile', disk_full)

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post('/astrophoto/v1/diagnostics/export', headers=BROWSER,
                                         json={'selector': {'kind': 'event_id', 'id': event_id}})
            assert response.status == 507
            assert (await response.json())['error']['code'] == 'INSUFFICIENT_DISK_SPACE'

    try:
        asyncio.run(exercise())
    finally:
        runtime.runlog.close()


def test_export_does_not_return_a_partial_archive_when_attachment_disappears(tmp_path, monkeypatch):
    from astrophoto.system.log_events import Attachment

    runtime = _runtime(tmp_path)
    event_id = _fail(runtime, attachment=Attachment('siril_output_tail', 'output'))
    monkeypatch.setattr(runtime.runlog, 'attachment', lambda _event_id: None)

    async def exercise():
        async with _client(runtime) as client:
            response = await client.post('/astrophoto/v1/diagnostics/export', headers=BROWSER,
                                         json={'selector': {'kind': 'event_id', 'id': event_id}})
            assert response.status == 503
            assert (await response.json())['error']['details']['stage'] == 'read_attachment'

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
