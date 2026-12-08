import asyncio

import httpx
import pytest
from fastmcp import Client

from astrophoto_mcp.server import create_server


@pytest.mark.parametrize("phase", ["waiting_retry", "waiting_user"])
def test_waiting_storage_is_reported_without_opening(monkeypatch, phase):
    monkeypatch.delenv("COMFYUI_URL", raising=False)
    requests = []

    def respond(request):
        if request.url.port != 8188:
            raise httpx.ConnectError("offline", request=request)
        requests.append((request.method, request.url.path))
        if request.url.path == "/astrophoto/v1/status":
            return httpx.Response(200, json={
                "extension": {"id": "ComfyUI_AstroPhoto"}, "runtime": {"routes_registered": True},
                "data_home": "fixture-data", "storage_instance_id": None,
                "storage": {"status": phase, "error": {"code": "DATABASE_MISSING"}},
                "capabilities": {"assets": {"available": False}, "equipment": {"available": False}},
            })
        return httpx.Response(200, json={"system": {}})

    async def run():
        url = "http://127.0.0.1:8188"
        async with Client(create_server(url, transport=httpx.MockTransport(respond)), mode="legacy") as client:
            status = (await client.call_tool("connection_status", {})).data
            assert status["storage_status"] == phase
            assert status["storage_error"] == "DATABASE_MISSING"
            with pytest.raises(Exception, match="INSTANCE_UNAVAILABLE") as failure:
                await client.call_tool("project_list", {})
            if phase == "waiting_retry":
                assert "retries opening the library automatically" in str(failure.value)
                assert "panel" not in str(failure.value)
            else:
                assert "Open the AstroPhoto panel" in str(failure.value)
            assert all(method == "GET" for method, _ in requests)
            assert all(path != "/astrophoto/v1/storage/open" for _, path in requests)

    asyncio.run(run())
