import asyncio
import logging

import fastmcp
import httpx
from fastmcp.server.mixins import transport
from tests_new.support.listener import available_port, reserve

from astrophoto_new.core.config import McpSettings
from astrophoto_new.mcp import server
from astrophoto_new.mcp.lifecycle import Listener


def test_invalid_guide_releases_socket_and_reloads(tmp_path, monkeypatch):
    source = server.GUIDE.read_bytes()
    path = tmp_path / "astrophoto-management" / "SKILL.md"
    path.parent.mkdir()
    projects = tmp_path / "projects"
    projects.mkdir()
    (projects / "SKILL.md").write_bytes((server.GUIDE.parent.parent / "projects" / "SKILL.md").read_bytes())
    monkeypatch.setattr(server, "GUIDE", path)
    port = available_port()
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(port))

    async def exercise():
        listener = Listener(trusted_local=True)
        try:
            for invalid in (None, b"bad guide", b"\xff"):
                if invalid:
                    path.write_bytes(invalid)
                await listener.retry()
                assert listener.details().error.code == "GUIDE_INVALID"
                with reserve(port):
                    pass
            path.write_bytes(source)
            await listener.retry()
            assert listener.details().status == "running"
        finally:
            await listener.close()

    asyncio.run(exercise())


def test_default_http_authority_in_memory():
    async def exercise():
        embedded, lifespan = server.build(McpSettings(port=80, graceful_shutdown_seconds=9), lambda: None)
        assert embedded.config.timeout_graceful_shutdown == 9
        async with lifespan, httpx.AsyncClient(transport=httpx.ASGITransport(app=embedded.boundary)) as client:
            for host in ("127.0.0.1", "127.0.0.1:80"):
                for origin in ("http://127.0.0.1", "http://127.0.0.1:80"):
                    response = await client.post("http://127.0.0.1/mcp", headers={"Host": host, "Origin": origin}, json={})
                    assert response.status_code not in (403, 421)
            for host in ("127.0.0.1:81", "localhost", "127.0.0.1:080"):
                assert (await client.post("http://127.0.0.1/mcp", headers={"Host": host})).status_code == 403

    asyncio.run(exercise())


def test_uvicorn_access_logger_survives_retry_and_close(monkeypatch):
    records = []
    handler = logging.Handler()
    handler.emit = records.append
    logger = logging.getLogger("uvicorn.access")
    monkeypatch.setattr(logger, "handlers", [handler])
    monkeypatch.setattr(logger, "propagate", True)
    monkeypatch.setattr(logger, "level", logging.INFO)

    def preserved():
        assert logger.handlers == [handler] and logger.propagate

    async def exercise():
        port = available_port()
        monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(port))
        listener = Listener(trusted_local=True)
        try:
            with reserve(port):
                await listener.retry()
                assert listener.summary().status == "failed"
            await listener.retry()
            preserved()
            async with httpx.AsyncClient(trust_env=False) as client:
                response = await client.get(listener.details().url + "?marker=private-path", headers={"Origin": "null"})
                assert response.status_code == 403
            assert records == []
        finally:
            await listener.close()
        preserved()

    asyncio.run(exercise())


def test_sdk_defaults_cannot_enable_debug_or_override_transport(monkeypatch):
    monkeypatch.setattr(fastmcp.settings, "debug", True)
    monkeypatch.setattr(fastmcp.settings, "json_response", True)
    monkeypatch.setattr(fastmcp.settings, "http_session_idle_timeout", None)
    calls = []
    original = transport.create_streamable_http_app

    def capture(**kwargs):
        calls.append(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(transport, "create_streamable_http_app", capture)

    async def exercise():
        embedded, lifespan = server.build(McpSettings(port=18766), lambda: None)
        assert not embedded.boundary.app.debug
        assert calls[0]["json_response"] is False and calls[0]["session_idle_timeout"] == "auto"
        assert fastmcp.settings.debug and fastmcp.settings.json_response

        async def fail(request):
            raise RuntimeError("private-detail")

        from starlette.routing import Route

        embedded.boundary.app.router.routes.insert(0, Route("/fault", fail))
        async with lifespan, httpx.AsyncClient(transport=httpx.ASGITransport(app=embedded.boundary, raise_app_exceptions=False)) as client:
            response = await client.get("http://127.0.0.1:18766/fault")
            assert response.status_code == 500
            assert "private-detail" not in response.text and "Traceback" not in response.text

    asyncio.run(exercise())
