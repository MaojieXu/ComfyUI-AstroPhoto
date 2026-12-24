import asyncio
from contextlib import asynccontextmanager, nullcontext
from threading import Event
from unittest.mock import Mock

import httpx
import pytest
from filelock import FileLock, Timeout
from tests.support.listener import available_port, reserve
from tests.support.probe import Probe
from tests.support.probe_adapters import probe_catalog

from astrophoto.app import Application
from astrophoto.core import concurrency
from astrophoto.core.config import RuntimeAppSettings, RuntimeMcpSettings
from astrophoto.mcp import server
from astrophoto.mcp.lifecycle import Listener


@pytest.fixture
def port():
    return available_port()


@pytest.fixture
def listener(monkeypatch, port):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(port))
    return Listener(trusted_local=True)


def test_coalesced_retry_waiter_cancellation_and_shutdown(listener, monkeypatch, port):
    async def exercise():
        entered, released = asyncio.Event(), asyncio.Event()
        attempts = []

        @asynccontextmanager
        async def lifespan():
            attempts.append("entered")
            try:
                entered.set()
                await asyncio.Event().wait()
                yield
            finally:
                released.set()

        def build(settings, ready, catalog):
            return server.EmbeddedServer(None, settings, ready), lifespan()

        monkeypatch.setattr(server, "build", build)
        one, two = (asyncio.create_task(listener.retry()) for _ in range(2))
        await asyncio.wait_for(entered.wait(), 3)
        one.cancel()
        with pytest.raises(asyncio.CancelledError):
            await one
        assert not two.done() and listener.details().url is None
        await asyncio.gather(listener.close(), listener.close(), two)
        await listener.retry()
        assert attempts == ["entered"] and released.is_set()
        assert listener.summary().status == "stopped"
        with reserve(port):
            pass

    asyncio.run(exercise())


def test_startup_system_exit_does_not_escape(listener, monkeypatch, port):
    async def fail(self, sockets=None):
        raise SystemExit(3)

    async def exercise():
        monkeypatch.setattr(server.EmbeddedServer, "startup", fail)
        await asyncio.wait_for(listener.retry(), 5)
        assert listener.details().error.code == "STARTUP_FAILED"
        assert listener.details().url is None
        with reserve(port):
            pass
        await listener.close()

    asyncio.run(exercise())


def test_abnormal_listener_exit_withdraws_address(listener, monkeypatch, port):
    async def exercise():
        stop = asyncio.Event()

        async def main_loop(self):
            await stop.wait()
            raise RuntimeError("private failure")

        monkeypatch.setattr(server.EmbeddedServer, "main_loop", main_loop)
        await listener.retry()
        assert listener.details().url
        stop.set()
        async with asyncio.timeout(5):
            while listener.summary().status != "failed":
                await asyncio.sleep(0.01)
        assert listener.details().url is None and listener.details().error.code == "LISTENER_EXITED"
        with reserve(port):
            pass
        await listener.close()

    asyncio.run(exercise())


def test_shutdown_does_not_repeat_uvicorn_drain_after_timeout(monkeypatch):
    async def exercise():
        embedded = server.EmbeddedServer(None, RuntimeMcpSettings(port=18766), lambda: None)
        socket_server = await asyncio.start_server(lambda reader, writer: writer.close(), "127.0.0.1", 0)
        embedded.servers = [socket_server]

        async def stalled_close():
            await asyncio.Event().wait()

        async def timed_out_shutdown(self, sockets=None):
            socket_server.close()
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(socket_server.wait_closed(), 0.01)

        monkeypatch.setattr(socket_server, "wait_closed", stalled_close)
        monkeypatch.setattr(server.uvicorn.Server, "serve", timed_out_shutdown)
        await asyncio.wait_for(embedded.serve(), 1)
        assert not socket_server.is_serving()

    asyncio.run(exercise())


def test_graceful_shutdown_drains_accepted_http(listener, monkeypatch, port):
    async def exercise():
        started, release = asyncio.Event(), asyncio.Event()

        async def action(scope, receive, send):
            started.set()
            await release.wait()
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"complete"})

        def build(settings, ready, catalog):
            return server.EmbeddedServer(action, settings, ready), nullcontext()

        monkeypatch.setattr(server, "build", build)
        await listener.retry()
        async with httpx.AsyncClient(trust_env=False) as client:
            request = asyncio.create_task(client.post(listener.details().url))
            try:
                await asyncio.wait_for(started.wait(), 3)
                closing = asyncio.create_task(listener.close())
                await asyncio.sleep(0.25)
                assert not closing.done() and listener.details().url is None
            finally:
                release.set()
            assert (await request).text == "complete"
            await asyncio.wait_for(closing, 3)
        with reserve(port):
            pass

    asyncio.run(exercise())


def test_closing_boundary_refuses_new_http_even_before_socket_closes():
    async def exercise():
        async def unexpected(scope, receive, send):
            pytest.fail("Late request entered MCP")

        embedded = server.EmbeddedServer(unexpected, RuntimeMcpSettings(port=18766), lambda: None)
        embedded.stop_accepting()
        transport = httpx.ASGITransport(app=embedded.boundary)
        async with httpx.AsyncClient(transport=transport) as client:
            assert (await client.post("http://127.0.0.1:18766/mcp")).status_code == 503

    asyncio.run(exercise())


def test_registered_tool_cancellation_waits_for_lease_and_late_failure(tmp_path, monkeypatch):
    entered, release, finished = Event(), Event(), Event()
    logger = Mock()
    monkeypatch.setattr(concurrency, "get_module_logger", lambda _: logger)

    def blocked(self):
        entered.set()
        try:
            assert release.wait(5)
            raise RuntimeError("late failure")
        finally:
            finished.set()

    monkeypatch.setattr(Probe, "get", blocked)

    async def exercise():
        settings = RuntimeAppSettings(data_home=tmp_path)
        app = Application(settings, trusted_local=True, services=Probe)
        await app.start()
        identity = app.storage.library_instance_identifier
        tool = await server.create_server(probe_catalog(app)).get_tool("call_tool")
        task = asyncio.create_task(tool.run({"name": "probe_get"}))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            task.cancel()
            closing = asyncio.create_task(app.close())
            async with asyncio.timeout(3):
                while app.storage.library_instance_identifier is not None:
                    await asyncio.sleep(0)
            assert not task.done() and not closing.done() and not finished.is_set()
            with pytest.raises(Timeout):
                FileLock(app.storage.library_storage_layout.library_lock_path, timeout=0).acquire()
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        await closing
        assert finished.is_set()
        logger.error.assert_called_once()
        assert logger.error.call_args.args == ("mcp.worker_failed",)
        assert str(logger.error.call_args.kwargs["error"]) == "late failure"
        reopened = Application(settings, trusted_local=True)
        await reopened.start()
        try:
            assert reopened.storage.library_instance_identifier == identity
        finally:
            await reopened.close()

    asyncio.run(exercise())
