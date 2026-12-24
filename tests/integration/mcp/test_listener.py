import asyncio
import json

import httpx
import pytest
from fastmcp import Client
from tests.support.http import client_for
from tests.support.listener import available_port, reserve

from astrophoto.api.middleware.security import RUNTIME_HEADER
from astrophoto.api.registry import build_routes
from astrophoto.api.router import BASE
from astrophoto.app import Application
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.errors.exceptions import StartupConfigurationError
from astrophoto.mcp.discovery import Catalog
from astrophoto.mcp.lifecycle import Listener


def listener(monkeypatch, port):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(port))
    return Listener(trusted_local=True)


def test_two_listeners_protocol_and_boundaries(monkeypatch):
    async def exercise():
        with reserve(0) as first:
            second = available_port()
        a, b = (listener(monkeypatch, port) for port in (first, second))
        try:
            await asyncio.gather(a.retry(), b.retry())
            assert a.details().url == f"http://127.0.0.1:{first}/mcp"
            assert b.details().url == f"http://127.0.0.1:{second}/mcp"
            async with Client(a.details().url) as client:
                assert {tool.name for tool in await client.list_tools()} == {
                    "usage_guide",
                    "list_tool_categories",
                    "list_category_tools",
                    "call_tool",
                }
            async with Client(a.details().url, mode="legacy") as client:
                assert client.initialize_result and await client.ping()
            async with httpx.AsyncClient(trust_env=False) as client:
                for headers in (
                    {"Host": f"localhost:{first}"},
                    {"Host": f"127.0.0.1:{second}"},
                    {"Origin": "null"},
                    {"Origin": f"http://127.0.0.1:{second}"},
                    {"Forwarded": "for=127.0.0.1"},
                    {"X-Forwarded-Host": "localhost"},
                    [("Origin", f"http://127.0.0.1:{first}")] * 2,
                ):
                    assert (await client.post(a.details().url, headers=headers, json={})).status_code == 403
                response = await client.post(a.details().url, headers={"Origin": f"http://127.0.0.1:{first}"}, json={})
                assert response.status_code != 403
            await a.close()
            assert a.details().url is None
            async with Client(b.details().url) as client:
                assert (await client.call_tool("list_tool_categories", {})).structured_content == {"categories": []}
        finally:
            await asyncio.gather(a.close(), b.close())
        with reserve(first), reserve(second):
            pass

    asyncio.run(exercise())


def test_http_collision_retry_same_port_and_database_cleanup(tmp_path, monkeypatch):
    async def exercise():
        with reserve(0) as first:
            second = available_port()
        mcp = listener(monkeypatch, first)
        monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(second))
        app = Application(RuntimeAppSettings(data_home=tmp_path), trusted_local=True, listener=mcp)
        headers = {"X-AstroPhoto-Local": "1", RUNTIME_HEADER: app.runtime.runtime_id, "Sec-Fetch-Site": "same-origin"}
        async with client_for(*build_routes(app), runtime=app.runtime) as client:
            trace_id = "a" * 32

            async def retry():
                response = await client.post(
                    BASE + "/mcp/retry", json={}, headers={**headers, "traceparent": f"00-{trace_id}-1234567890abcdef-01"}
                )
                assert response.status == 200
                return await response.json()

            try:
                with reserve(first):
                    await app.start()
                    failed = await retry()
                    assert failed["storage"]["status"] == "ready"
                    assert failed["mcp"] == {"status": "failed", "reason_code": "port_in_use"}
                    info = await (await client.get(BASE + "/mcp", headers=headers)).json()
                    assert info["error"] == {"code": "PORT_IN_USE", "port": first}
                    assert info["url"] is None
                for result in await asyncio.gather(*(retry() for _ in range(8))):
                    assert result["mcp"] == {"status": "running"}
                assert (await (await client.get(BASE + "/mcp", headers=headers)).json())["url"] == f"http://127.0.0.1:{first}/mcp"
                async with Client(mcp.details().url) as sdk:
                    assert (await sdk.call_tool("list_tool_categories", {})).structured_content == {"categories": []}
                    denied = await sdk.call_tool("unknown", {}, raise_on_error=False)
                    assert denied.is_error
                    request_id = json.loads(denied.content[0].text)["request_id"]
            finally:
                await app.close()
        rows = [json.loads(line) for line in next((tmp_path / "logs").glob("*.jsonl")).read_bytes().splitlines()]
        assert any(row["attributes"].get("trace_id") == trace_id for row in rows if row["event_name"] == "http.request")
        [failure] = [row["attributes"] for row in rows if row["event_name"] == "mcp.tool_failed"]
        assert failure["request_id"] == request_id
        assert failure.get("trace_id") != trace_id
        assert app.storage.library_lifecycle_status == "closed"
        with reserve(first):
            pass

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("port", "timeout", "fields"),
    [
        ("private-port", "5", ["port"]),
        ("18765", "private-timeout", ["graceful_shutdown_seconds"]),
        ("private-port", "private-timeout", ["port", "graceful_shutdown_seconds"]),
    ],
)
def test_invalid_listener_config_exposes_only_field_names_over_http(tmp_path, monkeypatch, port, timeout, fields):
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", port)
    monkeypatch.setenv("ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS", timeout)

    async def exercise():
        mcp = Listener(trusted_local=True)
        app = Application(RuntimeAppSettings(data_home=tmp_path), trusted_local=True, listener=mcp)
        headers = {"X-AstroPhoto-Local": "1", RUNTIME_HEADER: app.runtime.runtime_id}
        async with client_for(*build_routes(app), runtime=app.runtime) as client:
            try:
                await app.start()
                await mcp.retry()
                response = await client.get(BASE + "/status", headers=headers)
                assert response.status == 200
                snapshot = await response.json()
                assert snapshot["status"] == "degraded" and snapshot["storage"]["status"] == "ready"
                assert snapshot["mcp"] == {"status": "failed", "reason_code": "invalid_config"}
                response = await client.get(BASE + "/mcp", headers=headers)
                assert response.status == 200
                info = await response.json()
                assert info["error"] == {"code": "INVALID_CONFIG", "fields": fields}
                assert info["url"] is None
                assert "private-" not in json.dumps([snapshot, info])
            finally:
                await app.close()

    asyncio.run(exercise())


@pytest.mark.parametrize("fields", [None, {"unknown": "private-value"}])
def test_no_public_config_fields_omits_list(monkeypatch, fields):
    def fail():
        raise StartupConfigurationError(details={"fields": fields})

    monkeypatch.setattr("astrophoto.mcp.lifecycle.load_mcp_settings", fail)

    async def exercise():
        mcp = Listener(trusted_local=True)
        await mcp.retry()
        assert mcp.details().model_dump(exclude_unset=True)["error"] == {"code": "INVALID_CONFIG"}
        await mcp.close()

    asyncio.run(exercise())


@pytest.mark.parametrize("value", ["18765", "bad"])
def test_untrusted_deployment_never_listens_or_reports_config_fields(monkeypatch, value):
    async def exercise():
        monkeypatch.setenv("ASTROPHOTO_MCP_PORT", value)
        mcp = Listener(trusted_local=False)
        await mcp.retry()
        assert mcp.details().url is None and mcp.details().error.code == "UNTRUSTED_DEPLOYMENT"
        assert mcp.details().error.fields is None
        await mcp.close()

    asyncio.run(exercise())


def test_catalog_failure_is_local_to_mcp_and_retry_reassembles(tmp_path, monkeypatch):
    port = available_port()
    monkeypatch.setenv("ASTROPHOTO_MCP_PORT", str(port))
    broken = True

    def build():
        if broken:
            raise ValueError("invalid domain")
        return Catalog({}, ())

    async def exercise():
        nonlocal broken
        mcp = Listener(trusted_local=True, catalog_factory=build)
        app = Application(RuntimeAppSettings(data_home=tmp_path), trusted_local=True, listener=mcp)
        async with client_for(*build_routes(app), runtime=app.runtime) as client:
            try:
                await app.start()
                async with asyncio.timeout(5):
                    while mcp.summary().status == "starting":
                        await asyncio.sleep(0.01)
                response = await client.get(BASE + "/status", headers={"X-AstroPhoto-Local": "1"})
                snapshot = await response.json()
                assert response.status == 200 and snapshot["storage"]["status"] == "ready"
                assert snapshot["mcp"] == {"status": "failed", "reason_code": "startup_failed"}
                assert mcp.details().url is None
                with reserve(port):
                    pass
                broken = False
                await mcp.retry()
                assert mcp.summary().status == "running"
            finally:
                await app.close()

    asyncio.run(exercise())
