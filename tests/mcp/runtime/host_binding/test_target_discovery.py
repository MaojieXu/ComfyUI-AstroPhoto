import asyncio

import httpx
import pytest
from fastmcp import Client

from astrophoto.mcp.server import create_server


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


@pytest.mark.parametrize(("case", "message"), [
    ("unreachable", "could not be reached"),
    ("invalid-status", "did not report a valid AstroPhoto status"),
    ("unknown-library", "library status is unknown"),
])
def test_import_tools_keep_the_unknown_host_messages(monkeypatch, case, message):
    """The import tools still bind over HTTP, so their discovery messages stay reachable."""
    monkeypatch.delenv("COMFYUI_URL", raising=False)

    def respond(request):
        if case == "unreachable":
            raise httpx.ConnectError("offline", request=request)
        if case == "invalid-status":
            return httpx.Response(200, text="not JSON")
        return httpx.Response(200, json={"extension": {"id": "ComfyUI_AstroPhoto"},
                                         "runtime": {"routes_registered": True}})

    async def run():
        url = "http://127.0.0.1:8188"
        async with Client(create_server(url, transport=httpx.MockTransport(respond)), mode="legacy") as client:
            result = await client.call_tool("library_import", {
                "asset_type": "video", "name": "Clip", "source_paths": ["/data/clip.mp4"],
            }, raise_on_error=False)
            assert result.is_error
            text = result.content[0].text
            assert "INSTANCE_UNAVAILABLE" in text and message in text
            assert "panel" not in text.lower()

    asyncio.run(run())
