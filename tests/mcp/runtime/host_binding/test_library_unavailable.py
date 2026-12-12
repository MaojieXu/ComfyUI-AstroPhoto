import asyncio

import httpx
import pytest
from fastmcp import Client

from astrophoto.mcp.server import create_server


def _payload(status):
    return {
        "extension": {"id": "ComfyUI_AstroPhoto"}, "runtime": {"routes_registered": True},
        "data_home": "fixture-data", "storage_instance_id": "fixture-instance",
        "storage": {"status": status},
    }


@pytest.mark.parametrize(("case", "message"), [
    ("unreachable", "could not be reached"),
    ("invalid-status", "did not report a valid AstroPhoto status"),
    ("unregistered", "extension is not registered"),
    ("unknown-library", "library status is unknown"),
])
def test_library_tool_distinguishes_unknown_host_states(case, message):
    def handler(request):
        if case == "unreachable":
            raise httpx.ConnectError("offline", request=request)
        if case == "invalid-status":
            return httpx.Response(200, text="not JSON")
        if case == "unknown-library":
            return httpx.Response(200, json={"extension": {"id": "ComfyUI_AstroPhoto"},
                                             "runtime": {"routes_registered": True}})
        return httpx.Response(200, json={"extension": {"id": "Other"}, "runtime": {"routes_registered": False}})

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler))
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool("library_list", {}, raise_on_error=False)
            assert result.is_error
            text = result.content[0].text
            assert "INSTANCE_UNAVAILABLE" in text and message in text
            assert "panel" not in text.lower()
    asyncio.run(exercise())


@pytest.mark.parametrize(("status", "message", "opens_panel"), [
    ("not_open", "Open the AstroPhoto panel in ComfyUI.", True),
    ("waiting_retry", "retries opening the library automatically", False),
    ("waiting_user", "follow the storage error and recovery actions", True),
])
def test_library_tool_reports_the_storage_phase(status, message, opens_panel):
    def handler(request):
        assert request.url.path == "/astrophoto/v1/status"
        return httpx.Response(200, json=_payload(status))

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler))
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool("library_list", {}, raise_on_error=False)
            assert result.is_error
            text = result.content[0].text
            assert "INSTANCE_UNAVAILABLE" in text and message in text
            assert ("open the astrophoto panel" in text.lower()) is opens_panel
    asyncio.run(exercise())


def test_library_tool_calls_the_catalog_after_binding_a_ready_library():
    requests = []

    def handler(request):
        path = request.url.path
        requests.append((request.method, path, request.headers.get("X-AstroPhoto-Instance-ID")))
        if path == "/astrophoto/v1/status":
            return httpx.Response(200, json=_payload("ready"))
        assert path == "/astrophoto/v1/catalog/assets"
        return httpx.Response(200, json={"items": [], "next": None, "total": 0})

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler))
        async with Client(server, mode="legacy") as client:
            result = await client.call_tool("library_list", {})
            assert not result.is_error
            assert result.data["items"] == [] and result.data["total"] == 0
    asyncio.run(exercise())
    assert requests[0][:2] == ("GET", "/astrophoto/v1/status")
    assert [request[:2] for request in requests[1:]] == [("GET", "/astrophoto/v1/catalog/assets")]
    assert all(request[2] == "fixture-instance" for request in requests[1:])
