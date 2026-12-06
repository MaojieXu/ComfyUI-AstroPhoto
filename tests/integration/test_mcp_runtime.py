"""Real loopback lifecycle and boundary checks for the embedded MCP listener."""

import asyncio
import socket

import httpx

from astrophoto.host import mcp_runtime


def test_listener_conflict_retry_boundary_and_shutdown(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    held = socket.socket()
    held.bind(("127.0.0.1", 0))
    held.listen()
    port = held.getsockname()[1]
    monkeypatch.setattr(mcp_runtime, "MCP_PORT", port)
    runtime = mcp_runtime.McpRuntime("http://127.0.0.1:8188", "runtime-id")

    async def exercise():
        failed = await runtime.start()
        assert failed["status"] == "failed"
        assert failed["error"]["code"] == "PORT_IN_USE"
        held.close()
        assert (await runtime.start())["status"] == "starting"
        for _ in range(500):
            if runtime.phase != "starting":
                break
            await asyncio.sleep(.01)
        assert runtime.phase == "running", runtime.error
        other = mcp_runtime.McpRuntime("http://127.0.0.1:8189", "other-runtime")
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
        probe = socket.socket()
        try:
            probe.bind(("127.0.0.1", port))
        finally:
            probe.close()

    try:
        asyncio.run(exercise())
    finally:
        held.close()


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
        runtime = mcp_runtime.McpRuntime("http://127.0.0.1:8188", "runtime-id")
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
        runtime = mcp_runtime.McpRuntime("http://127.0.0.1:8188", "runtime-id")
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


def test_private_host_route_requires_both_instance_token_and_runtime_identity(tmp_path):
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
        path = runtime.mcp_route_prefix + "/astrophoto/v1/status"
        async with TestClient(TestServer(app)) as client:
            assert (await client.get(path)).status == 403
            assert (await client.get(path, headers={**identity, "X-AstroPhoto-Runtime-ID": "wrong"})).status == 403
            assert (await client.get("/astrophoto-instance/old/astrophoto/v1/status", headers=identity)).status == 404
            response = await client.get(path, headers=identity)
            assert response.status == 200
            assert response.headers["X-AstroPhoto-Runtime-ID"] == runtime.runtime_instance_id
            from astrophoto_mcp.api.status import inspect_host
            from astrophoto_mcp.api.http import HTTPSession
            session = HTTPSession(host_instance_id=runtime.runtime_instance_id,
                                  route_prefix=runtime.mcp_route_prefix + "/")
            alive, host = await inspect_host(str(client.make_url("/")), session=session)
            assert alive and host.registered and host.library_status == "not_open"
        runtime.lifecycle.close()
        runtime.runlog.close()

    asyncio.run(exercise())


def test_dependency_repair_command_quotes_powershell_paths():
    command = mcp_runtime._powershell_repair_command(
        r"C:\Program Files\User's Python\python.exe", r"C:\My Nodes\Astro's Photo\requirements.txt")
    assert command == ("& 'C:\\Program Files\\User''s Python\\python.exe' -m pip install -r "
                       "'C:\\My Nodes\\Astro''s Photo\\requirements.txt'")

