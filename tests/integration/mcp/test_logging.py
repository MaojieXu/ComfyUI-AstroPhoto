import asyncio
import json
from threading import Event
from types import SimpleNamespace

import pytest
from fastmcp import Client
from tests.support.http import client_for
from tests.support.mcp import sample_operation

from astrophoto.api.registry import build_routes
from astrophoto.api.router import BASE
from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.exceptions import WriteUnconfirmedError
from astrophoto.core.logging import bind_log_context, get_current_request_id
from astrophoto.mcp import entrypoints, server
from astrophoto.mcp.discovery import Catalog


@pytest.mark.parametrize("name,params,code", [("unknown", {}, "UNKNOWN_TOOL"), ("call_tool", {}, "INVALID_REQUEST")])
def test_blocked_failure_log_does_not_stall_http(tmp_path, monkeypatch, name, params, code):
    entered, release = Event(), Event()
    records = []

    def warning(event, **fields):
        entered.set()
        if release.wait(5):
            records.append((event, fields["request_id"]))

    monkeypatch.setattr(entrypoints, "get_module_logger", lambda _: SimpleNamespace(warning=warning))

    async def exercise():
        app = Application(RuntimeAppSettings(data_home=tmp_path), trusted_local=True)
        await app.start()
        try:
            async with client_for(*build_routes(app), runtime=app.runtime) as http, Client(server.create_server()) as client:
                task = asyncio.create_task(client.call_tool(name, params, raise_on_error=False))
                try:
                    assert await asyncio.to_thread(entered.wait, 3)
                    async with asyncio.timeout(3):
                        response = await http.get(BASE + "/status", headers={"X-AstroPhoto-Local": "1"})
                        assert response.status == 200 and not task.done()
                finally:
                    release.set()
                result = await task
                assert result.is_error
                body = json.loads(result.content[0].text)
                assert body["error"]["code"] == code
                assert records == [("mcp.tool_failed", body["request_id"])]
        finally:
            await app.close()

    asyncio.run(exercise())


def test_logging_exception_preserves_write_receipt(monkeypatch, capsys):
    def broken(*args, **kwargs):
        raise OSError("private-log-detail")

    monkeypatch.setattr(entrypoints, "get_module_logger", lambda _: SimpleNamespace(warning=broken))
    attempts = []

    def write(_):
        attempts.append(get_current_request_id())
        raise WriteUnconfirmedError(details={"record_id": 12})

    async def exercise():
        catalog = Catalog({"example": "Example"}, [sample_operation("write", execute=write, read_only=False)])
        async with Client(server.create_server(catalog)) as client:
            result = await client.call_tool("call_tool", {"name": "write"}, raise_on_error=False)
            assert result.is_error
            body = json.loads(result.content[0].text)
            assert attempts == [body["request_id"]] and body["request_id"]
            assert body["error"]["code"] == "WRITE_UNCONFIRMED"
            assert body["error"]["details"] == {"record_id": 12}
            output = capsys.readouterr().err
            assert body["request_id"] in output and "private-log-detail" not in output

    asyncio.run(exercise())


def test_overlapping_calls_restore_context_after_cancellation():
    async def exercise():
        middleware = entrypoints.PublicTools()
        context = SimpleNamespace(message=SimpleNamespace(name="call_tool"), fastmcp_context=None)
        active = asyncio.Event()
        seen = []

        async def wait_for_cancel(_):
            seen.append(get_current_request_id())
            active.set()
            await asyncio.Event().wait()

        async def cancel_one():
            try:
                await middleware.on_call_tool(context, wait_for_cancel)
            finally:
                assert get_current_request_id() == "parent"

        async def complete(_):
            seen.append(get_current_request_id())
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert get_current_request_id() == seen[1]
            return entrypoints.ToolResult(content="done")

        with bind_log_context(request_id="parent"):
            task = asyncio.create_task(cancel_one())
            await active.wait()
            await middleware.on_call_tool(context, complete)
            assert get_current_request_id() == "parent"
        assert all(seen) and len(set(seen + ["parent"])) == 3

    asyncio.run(exercise())
