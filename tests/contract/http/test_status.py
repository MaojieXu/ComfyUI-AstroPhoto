import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from filelock import FileLock
from tests.support.http import client_for
from tests.support.probe import Probe, Record

from astrophoto.api.dependencies import Scope
from astrophoto.api.middleware.security import INSTANCE_HEADER, RUNTIME_HEADER, AccessPolicy, BrowserTarget
from astrophoto.api.router import BASE, JsonRoute
from astrophoto.api.routes.status import mcp_routes, snapshot, status_route
from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.schemas.common import Empty
from astrophoto.schemas.status import ClientActivity, ListenerError, McpDetails, McpStatus

LOCAL = {"X-AstroPhoto-Local": "1"}


def application(root, *, trusted=True):
    return Application(RuntimeAppSettings(data_home=root), trusted_local=trusted, services=Probe)


def storage_routes():
    def read(ctx, call):
        return ctx.storage.active_library_services.get()

    def write(ctx, call):
        return ctx.storage.active_library_services.set("updated", 1)

    return [
        JsonRoute(
            method=method,
            path="/record",
            policy=AccessPolicy.LOCAL,
            target=BrowserTarget.STORAGE,
            scope=Scope.STORAGE,
            action=action,
            response_model=Record,
            body_model=Empty if method == "PATCH" else None,
        )
        for method, action in (("GET", read), ("PATCH", write))
    ]


@asynccontextmanager
async def opened(app, *routes):
    await app.start()
    try:
        async with client_for(status_route(app), *routes, runtime=app.runtime) as client:
            yield client
    finally:
        await app.close()


async def check(response, status, code=None):
    assert response.status == status
    assert response.headers["Cache-Control"] == "no-store"
    body = await response.json()
    assert body.pop("request_id") == response.headers["X-Request-ID"]
    if code:
        assert body["error"]["code"] == code
    return body


def test_live_status_and_degraded_storage(tmp_path):
    async def exercise():
        """Check readiness, lock contention and rejection of a damaged identity."""
        app = application(tmp_path)
        async with opened(app) as client:
            before = await check(await client.get(BASE + "/status", headers=LOCAL), 200)
            assert before == {
                "runtime_id": app.runtime.runtime_id,
                "status": "ready",
                "capabilities": {},
                "mcp": {"status": "stopped"},
                "storage": {"status": "ready", "instance_id": app.storage.library_instance_identifier},
            }
            assert (await client.get(BASE + "/mcp", headers=LOCAL)).status == 404
            assert (await client.post(BASE + "/mcp/retry", headers=LOCAL, json={})).status == 404
            await check(await client.get(BASE + "/status", headers=LOCAL, json={}), 422, "INVALID_REQUEST")
        with FileLock(app.storage.library_storage_layout.library_lock_path, timeout=0):
            unavailable = application(tmp_path)
            async with opened(unavailable, *storage_routes()) as client:
                status = await check(await client.get(BASE + "/status", headers=LOCAL), 200)
                assert status["status"] == "degraded"
                assert status["storage"] == {"status": "unavailable", "instance_id": None, "reason_code": "storage_in_use"}
                headers = {**LOCAL, RUNTIME_HEADER: status["runtime_id"], INSTANCE_HEADER: before["storage"]["instance_id"]}
                await check(await client.get(BASE + "/record", headers=headers), 503, "STORAGE_NOT_OPEN")
        (tmp_path / "database/identity.json").write_text("private-root", encoding="utf-8")
        async with opened(application(tmp_path)) as client:
            status = await check(await client.get(BASE + "/status", headers=LOCAL), 200)
            assert status["storage"] == {"status": "unavailable", "instance_id": None}
            assert str(tmp_path) not in str(status)

    asyncio.run(exercise())


def test_permissions_precede_identity_and_body(tmp_path):
    async def exercise():
        for trusted in (True, False):
            app = application(tmp_path, trusted=trusted)
            async with opened(app, *storage_routes()) as client:
                denied = [
                    {},
                    {**LOCAL, "Origin": "https://example.org"},
                    {**LOCAL, "X-AstroPhoto-Agent": "1"},
                    {**LOCAL, "X-Forwarded-For": "127.0.0.1"},
                    list(LOCAL.items()) * 2,
                ]
                if not trusted:
                    denied.append(LOCAL)
                for headers in denied:
                    response = await client.patch(BASE + "/record", headers=headers, data="invalid")
                    result = await check(response, 403, "UNAUTHORIZED_STORAGE_OPERATION")
                    assert RUNTIME_HEADER not in response.headers
                    for secret in (str(tmp_path), app.runtime.runtime_id, app.storage.library_instance_identifier, "Traceback"):
                        assert secret not in str(result)
                await check(await client.get(BASE + "/status"), 403, "UNAUTHORIZED_STORAGE_OPERATION")

    asyncio.run(exercise())


def test_real_read_write_headers_and_two_databases(tmp_path):
    async def exercise():
        original = application(tmp_path / "a")
        async with opened(original):
            old = {**LOCAL, RUNTIME_HEADER: original.runtime.runtime_id, INSTANCE_HEADER: original.storage.library_instance_identifier}
        for name in ("a", "b"):
            app = application(tmp_path / name)
            async with opened(app, *storage_routes()) as client:
                current = {**LOCAL, RUNTIME_HEADER: app.runtime.runtime_id, INSTANCE_HEADER: app.storage.library_instance_identifier}
                for method in ("GET", "PATCH"):

                    async def reject(headers, status, method=method):
                        response = await client.request(method, BASE + "/record", headers=headers)
                        return await check(response, status, "INVALID_REQUEST" if status == 422 else "TARGET_INSTANCE_MISMATCH")

                    for key in (RUNTIME_HEADER, INSTANCE_HEADER):
                        await reject({k: v for k, v in current.items() if k != key}, 422)
                        await reject([*current.items(), (key, current[key])], 409)
                        await reject({**current, key: ""}, 409)
                    assert (await reject(old, 409))["error"]["stage"] == "check_runtime"
                    if name == "b":
                        mismatch = await reject({**current, INSTANCE_HEADER: old[INSTANCE_HEADER]}, 409)
                        assert mismatch["error"]["stage"] == "check_instance"
                assert (await check(await client.get(BASE + "/record", headers=current), 200))["row_version"] == 1
                if name == "b":
                    assert (await check(await client.patch(BASE + "/record", headers=current, json={}), 200))["row_version"] == 2
        for name, expected in (("a", "before"), ("b", "updated")):
            app = application(tmp_path / name)
            async with opened(app):
                with app.storage.acquire_library_service_binding() as binding:
                    assert binding.active_library_services.get().value == expected

    asyncio.run(exercise())


def test_injected_mcp_contract_only(tmp_path):
    async def exercise():
        app = application(tmp_path)
        await app.start()
        running = False
        attempts = 0

        def summary():
            return McpStatus(status="running") if running else McpStatus(status="failed", reason_code="port_in_use")

        def details():
            return McpDetails(
                status=summary().status,
                transport="streamable_http",
                url="http://127.0.0.1:8766/mcp" if running else None,
                recent_clients=[ClientActivity(name="Codex", last_seen=datetime(2026, 1, 1, tzinfo=UTC), active=True)] if running else [],
                error=None if running else ListenerError(code="PORT_IN_USE", port=8765),
            )

        async def retry():
            nonlocal attempts
            attempts += 1
            return snapshot(app, summary())

        headers = {**LOCAL, RUNTIME_HEADER: app.runtime.runtime_id}
        browser = {**headers, "Sec-Fetch-Site": "same-origin"}
        try:
            async with client_for(status_route(app, summary), *mcp_routes(details, retry), runtime=app.runtime) as client:
                url = BASE + "/mcp"
                await check(await client.get(url), 403, "UNAUTHORIZED_STORAGE_OPERATION")
                await check(await client.get(url, headers=LOCAL), 422, "INVALID_REQUEST")
                await check(await client.get(url, headers={**headers, RUNTIME_HEADER: "old"}), 409, "TARGET_INSTANCE_MISMATCH")
                await check(await client.post(url + "/retry", headers=headers, json={}), 403, "UNAUTHORIZED_STORAGE_OPERATION")
                await check(
                    await client.post(url + "/retry", headers={**browser, "Origin": "https://example.org"}, json={}),
                    403,
                    "UNAUTHORIZED_STORAGE_OPERATION",
                )
                await check(
                    await client.post(url + "/retry", headers={**LOCAL, "Sec-Fetch-Site": "same-origin"}, json={}), 422, "INVALID_REQUEST"
                )
                for body in (b"", b'{"unknown":1}', b"[]"):
                    await check(
                        await client.post(url + "/retry", headers={**browser, "Content-Type": "application/json"}, data=body),
                        422,
                        "INVALID_REQUEST",
                    )
                assert attempts == 0
                for running in (False, True):
                    receipt = await check(await client.post(url + "/retry", headers=browser, json={}), 200)
                    assert receipt == await check(await client.get(BASE + "/status", headers=LOCAL), 200)
                    assert receipt["status"] == ("ready" if running else "degraded")
                    assert receipt["mcp"] == summary().model_dump(exclude_unset=True)
                    assert await check(await client.get(url, headers=headers), 200) == details().model_dump(mode="json", exclude_unset=True)
                assert attempts == 2
        finally:
            await app.close()

    asyncio.run(exercise())


def test_starting_and_closed_snapshots_and_idle_listener(tmp_path, monkeypatch):
    async def exercise():
        app = application(tmp_path)
        await app.start()
        state = "opening"
        monkeypatch.setattr(app.storage, "read_library_storage_snapshot", lambda: (state, None, None))

        def summary():
            return McpStatus(status="starting" if state == "opening" else "running")

        def details():
            return McpDetails(status="running", transport="streamable_http", url="http://127.0.0.1:8766/mcp", recent_clients=[], error=None)

        async def retry():
            raise AssertionError("Read-only snapshot")

        try:
            async with client_for(status_route(app, summary), *mcp_routes(details, retry), runtime=app.runtime) as client:
                for state, overall in (("opening", "starting"), ("closed", "degraded")):
                    data = await check(await client.get(BASE + "/status", headers=LOCAL), 200)
                    assert data["storage"] == {"status": state, "instance_id": None}
                    assert data["status"] == overall
                result = await check(await client.get(BASE + "/mcp", headers={**LOCAL, RUNTIME_HEADER: app.runtime.runtime_id}), 200)
                assert result["recent_clients"] == [] and result["error"] is None and result["url"] == "http://127.0.0.1:8766/mcp"
        finally:
            await app.close()

    asyncio.run(exercise())
