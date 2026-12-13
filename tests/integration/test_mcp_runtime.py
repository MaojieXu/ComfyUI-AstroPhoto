"""Real loopback lifecycle and boundary checks for the embedded MCP listener."""

import asyncio
import socket
from threading import Event

import httpx
import pytest

from astrophoto.host import mcp_runtime


def test_listener_conflict_retry_boundary_and_shutdown(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    held = socket.socket()
    held.bind(("127.0.0.1", 0))
    held.listen()
    port = held.getsockname()[1]
    monkeypatch.setattr(mcp_runtime, "MCP_PORT", port)
    events = []
    started = []

    def on_started():
        started.append(port)
        return True

    runtime = mcp_runtime.McpRuntime("http://127.0.0.1:8188", event_sink=events.append,
                                    on_started=on_started)

    async def exercise():
        failed = await runtime.start()
        assert failed["status"] == "failed"
        assert failed["error"]["code"] == "PORT_IN_USE"
        assert failed["error"]["reason_code"] == "mcp_port_in_use"
        assert events[-1]["outcome"] == "failed"
        assert events[-1]["stage"] == "bind_listener"
        held.close()
        assert (await runtime.start())["status"] == "starting"
        for _ in range(500):
            if runtime.phase != "starting":
                break
            await asyncio.sleep(.01)
        assert runtime.phase == "running", runtime.error
        other = mcp_runtime.McpRuntime("http://127.0.0.1:8189")
        assert (await other.start())["error"]["code"] == "PORT_IN_USE"
        async with httpx.AsyncClient(trust_env=False) as client:
            base = f"http://127.0.0.1:{port}/mcp"
            denied = await client.post(base, headers={"Origin": "http://evil.example"})
            assert denied.status_code == 403
            denied = await client.post(base, headers={"Host": "evil.example"})
            assert denied.status_code == 403
            response = await client.post(base, headers={"Accept": "application/json, text/event-stream"}, json={
                "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                    "protocolVersion": "2025-03-26", "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            })
            assert response.status_code == 200, response.text
            assert "mcp-session-id" in response.headers
        await runtime.close()
        assert runtime.phase == "stopped"
        assert [event["outcome"] for event in events
                if event["event_name"] == "mcp.server" and event["phase"] == "finished"] == ["failed"]
        assert started == [port]
        probe = socket.socket()
        try:
            probe.bind(("127.0.0.1", port))
        finally:
            probe.close()

    try:
        asyncio.run(exercise())
    finally:
        held.close()


def test_asgi_startup_exit_reports_failure_without_exiting_host():
    class Server:
        started = False

        async def serve(self, sockets):
            raise SystemExit(3)

    events = []
    listener = mcp_runtime.McpRuntime("http://127.0.0.1:8188", event_sink=events.append)
    listener.phase = "starting"
    with socket.socket() as sock:
        asyncio.run(listener._serve(Server(), sock))
    assert listener.phase == "failed"
    assert listener.error["code"] == "START_FAILED"
    assert events[-1]["reason_code"] == "mcp_start_failed"


def test_close_during_startup_preserves_stopping_state():
    class Socket:
        closed = False

        def close(self):
            self.closed = True

    class Server:
        started = False
        should_exit = False

        def __init__(self):
            self.entered = asyncio.Event()
            self.resume = asyncio.Event()

        async def serve(self, sockets):
            self.entered.set()
            await self.resume.wait()
            self.started = True

    async def exercise():
        runtime = mcp_runtime.McpRuntime("http://127.0.0.1:8188")
        server, sock = Server(), Socket()
        runtime.phase, runtime._server = "starting", server
        runtime._task = asyncio.create_task(runtime._serve(server, sock))
        await server.entered.wait()
        closing = asyncio.create_task(runtime.close())
        await asyncio.sleep(0)
        assert runtime.phase == "stopping" and server.should_exit
        server.resume.set()
        await closing
        assert runtime.phase == "stopped" and runtime.error is None and sock.closed

    asyncio.run(exercise())


def test_cancelling_supervisor_cancels_server_before_socket_close():
    class Socket:
        closed = False

        def close(self):
            self.closed = True

    class Server:
        started = False

        def __init__(self):
            self.entered = asyncio.Event()
            self.finished = False

        async def serve(self, sockets):
            self.entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                assert not sockets[0].closed
                self.finished = True

    async def exercise():
        runtime = mcp_runtime.McpRuntime("http://127.0.0.1:8188")
        server, sock = Server(), Socket()
        runtime.phase = "starting"
        supervisor = asyncio.create_task(runtime._serve(server, sock))
        await server.entered.wait()
        supervisor.cancel()
        await asyncio.gather(supervisor, return_exceptions=True)
        assert server.finished and sock.closed

    asyncio.run(exercise())


def test_runtime_identity_confirmation_requires_matching_local_request():
    from contextlib import nullcontext
    from types import SimpleNamespace

    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from astrophoto.api.contract import RouteSpec
    from astrophoto.api.dispatch import handler, native_handler

    async def exercise():
        runtime = SimpleNamespace(trusted_local=True, runlog=None, runtime_instance_id="secret-runtime", storage=object())
        runtime.lifecycle = SimpleNamespace(storage_request=lambda: nullcontext(runtime.storage))
        spec = RouteSpec("GET", "/typed", lambda *_: {"count": 1}, group="test", auth="public", typed=False)
        async def native_action(_request):
            return web.json_response({"ok": True})
        native = RouteSpec("GET", "/native", native_action, group="test", auth="public", native=True)
        app = web.Application()
        app.router.add_get("/typed", handler(runtime, spec))
        app.router.add_get("/native", native_handler(runtime, native))
        async with TestClient(TestServer(app)) as client:
            for path in ("/typed", "/native"):
                plain = await client.get(path)
                assert "X-AstroPhoto-Runtime-ID" not in plain.headers
                wrong = await client.get(path, headers={"X-AstroPhoto-Runtime-ID": "wrong"})
                assert wrong.status == 409 and "X-AstroPhoto-Runtime-ID" not in wrong.headers
                denied = await client.get(path, headers={"X-AstroPhoto-Runtime-ID": "secret-runtime",
                                                         "Host": "evil.example"})
                assert "X-AstroPhoto-Runtime-ID" not in denied.headers
                correct = await client.get(path, headers={"X-AstroPhoto-Runtime-ID": "secret-runtime"})
                assert correct.status == 200
                assert correct.headers["X-AstroPhoto-Runtime-ID"] == "secret-runtime"

    asyncio.run(exercise())


def test_only_public_routes_are_registered_and_agent_headers_grant_no_ui_access(tmp_path):
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from astrophoto.api.routes import register_routes
    from astrophoto.core.config import AppConfig
    from astrophoto.host.bootstrap import bootstrap

    async def exercise():
        runtime = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "1", tmp_path))
        runtime.mcp = object()
        runtime.trusted_local = True
        routes = web.RouteTableDef()
        register_routes(routes, runtime)
        app = web.Application()
        app.add_routes(routes)
        identity = {"X-AstroPhoto-Agent": "1", "X-AstroPhoto-Runtime-ID": runtime.runtime_instance_id}
        try:
            assert all(route.path.startswith("/astrophoto/v1/") for route in routes)
            assert not hasattr(runtime, "mcp_route_prefix")
            async with TestClient(TestServer(app)) as client:
                old = "/astrophoto-instance/old/astrophoto/v1/status"
                assert (await client.get(old, headers=identity)).status == 404
                response = await client.get("/astrophoto/v1/status", headers=identity)
                assert response.status == 200
                assert response.headers["X-AstroPhoto-Runtime-ID"] == runtime.runtime_instance_id
                denied = await client.get("/astrophoto/v1/diagnostics/session-log", headers=identity)
                assert denied.status == 403
                payload = await denied.json()
                assert payload["error"]["code"] == "UNAUTHORIZED_STORAGE_OPERATION"
                assert denied.headers["X-Request-ID"] == payload["request_id"]
        finally:
            runtime.lifecycle.close()
            runtime.runlog.close()

    asyncio.run(exercise())


def test_dependency_repair_command_quotes_powershell_paths():
    command = mcp_runtime._powershell_repair_command(
        r"C:\Program Files\User's Python\python.exe", r"C:\My Nodes\Astro's Photo\requirements.txt")
    assert command == ("& 'C:\\Program Files\\User''s Python\\python.exe' -m pip install -r "
                       "'C:\\My Nodes\\Astro''s Photo\\requirements.txt'")


def test_equipment_service_follows_one_live_storage_instance(tmp_path):
    """Same-name devices in two instances stay separate, and a closed storage stops answering."""
    from astrophoto.core.config import AppConfig
    from astrophoto.core.errors import StorageError
    from astrophoto.equipment.devices.schemas import CreateDevice
    from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
    from astrophoto.host.services import HostServices

    first = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", tmp_path / "first"))
    second = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", tmp_path / "second"))
    try:
        initialize_storage_runtime(first)
        initialize_storage_runtime(second)
        first.storage.equipment.create_equipment(
            CreateDevice(equipment_type="camera", name="Camera", product_name="First model"))
        second.storage.equipment.create_equipment(
            CreateDevice(equipment_type="camera", name="Camera", product_name="Second model"))
        services = HostServices(first, "http://127.0.0.1:8188")
        first_id = first.storage.workspaces.instance_id
        second_id = second.storage.workspaces.instance_id
        assert first_id != second_id

        async def exercise():
            assert (await services.equipment.resolve("equipment", "Camera"))["product_name"] == "First model"
            assert (await HostServices(second, "http://127.0.0.1:8188").equipment.resolve("equipment", "Camera"))["product_name"] == "Second model"
            with pytest.raises(StorageError) as missing:
                await services.equipment.resolve("equipment", "Missing")
            assert missing.value.code == "EQUIPMENT_NOT_FOUND"

        asyncio.run(exercise())

        first.lifecycle.close()
        assert first.storage is None
        with pytest.raises(StorageError):
            asyncio.run(services.equipment.resolve("equipment", "Camera"))
    finally:
        first.lifecycle.close()
        second.lifecycle.close()


def test_equipment_service_keeps_storage_open_until_the_read_finishes(tmp_path, monkeypatch):
    from astrophoto.core.config import AppConfig
    from astrophoto.equipment.devices.schemas import CreateDevice
    from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
    from astrophoto.host.services import HostServices

    runtime = bootstrap(lambda: True, AppConfig("ComfyUI_AstroPhoto", "0.0.1", tmp_path / "storage"))
    initialize_storage_runtime(runtime)
    storage = runtime.storage
    storage.equipment.create_equipment(CreateDevice(
        equipment_type="camera", name="Camera", product_name="Model"))
    resolve_name = storage.equipment.resolve_name
    entered = Event()
    release = Event()

    def pause_read(name):
        entered.set()
        assert release.wait(10), "the test did not resume the equipment read"
        return resolve_name(name)

    monkeypatch.setattr(storage.equipment, "resolve_name", pause_read)
    services = HostServices(runtime, "http://127.0.0.1:8188")

    async def exercise():
        reading = asyncio.create_task(services.equipment.resolve("equipment", "Camera"))
        try:
            assert await asyncio.to_thread(entered.wait, 5)
            closing = asyncio.create_task(asyncio.to_thread(runtime.lifecycle.close))
            try:
                async with asyncio.timeout(5):
                    while runtime.lifecycle.phase == "ready":
                        await asyncio.sleep(0)
                assert runtime.lifecycle.phase == "closing"
                assert not (await asyncio.wait({closing}, timeout=0.5))[0], "storage closed while the query was paused"
            finally:
                release.set()
                await asyncio.gather(reading, closing)
        finally:
            release.set()
            await reading
        assert reading.result()["name"] == "Camera"

    try:
        asyncio.run(exercise())
    finally:
        runtime.lifecycle.close()


@pytest.mark.parametrize("path", ["/astrophoto/v1/status", "/astrophoto-instance/old/astrophoto/v1/status"])
def test_mcp_observer_blocks_extension_http_in_nested_helpers(path):
    from types import SimpleNamespace

    from astrophoto.mcp.runtime.runlog import RunLog, ToolRunLog

    async def helper(_context):
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(200))) as client:
            await client.get("http://127.0.0.1:8188" + path)

    context = SimpleNamespace(message=SimpleNamespace(name="probe"))
    with pytest.raises(pytest.fail.Exception, match="probe called an extension HTTP route"):
        asyncio.run(ToolRunLog(RunLog()).on_call_tool(context, helper))
