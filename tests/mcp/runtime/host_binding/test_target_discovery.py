"""Target discovery for the host address a migrated tool was bound to.

Every business tool now reads the instance from the injected host service, so the HTTP
discovery helper is exercised directly instead of through a tool.
"""

import asyncio

import httpx
import pytest
from fastmcp.exceptions import ToolError

from astrophoto.mcp.api.http import PublicHTTP
from astrophoto.mcp.api.status import target_binding


@pytest.mark.parametrize("phase", ["waiting_retry", "waiting_user"])
def test_waiting_storage_is_reported_without_opening(phase):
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
        with pytest.raises(ToolError, match="INSTANCE_UNAVAILABLE") as failure:
            await target_binding(PublicHTTP("http://127.0.0.1:8188", httpx.MockTransport(respond)))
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
def test_target_discovery_keeps_the_unknown_host_messages(case, message):
    def respond(request):
        if case == "unreachable":
            raise httpx.ConnectError("offline", request=request)
        if case == "invalid-status":
            return httpx.Response(200, text="not JSON")
        return httpx.Response(200, json={"extension": {"id": "ComfyUI_AstroPhoto"},
                                         "runtime": {"routes_registered": True}})

    async def run():
        with pytest.raises(ToolError, match="INSTANCE_UNAVAILABLE") as failure:
            await target_binding(PublicHTTP("http://127.0.0.1:8188", httpx.MockTransport(respond)))
        text = str(failure.value)
        assert message in text
        assert "panel" not in text.lower()

    asyncio.run(run())
