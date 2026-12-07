import asyncio

import httpx
import pytest
from fastmcp import Client

from astrophoto_mcp.server import create_server


@pytest.mark.parametrize(("host", "storage_status"), [
    ("comfy.test", None),
    ("127.0.0.1", "ready"),
    ("127.0.0.1", "not_open"),
])
def test_connection_status_reports_host_and_storage(host, storage_status):
    paths = []

    def handler(request):
        path = request.url.path
        paths.append(path)
        if path.endswith("/astrophoto/v1/status"):
            assert storage_status is not None
            return httpx.Response(200, json={
                "extension": {"id": "ComfyUI_AstroPhoto"}, "runtime": {"routes_registered": True},
                "data_home": "fixture-data", "storage_instance_id": "fixture-instance",
                "storage": {"status": storage_status},
            })
        data = {"system": {"os": "test"}} if path.endswith("system_stats") else {"AstroPhotoFileSource": {}}
        return httpx.Response(200, json=data)

    async def exercise():
        server = create_server(f"http://{host}/proxy", transport=httpx.MockTransport(handler))
        async with Client(server) as client:
            result = await client.call_tool("connection_status", {})
            assert not result.is_error
            expected = {
                "reachable": True, "extension_registered": True, "system": {"os": "test"},
                "source": "bound", "address": f"http://{host}/proxy/",
            }
            expected_paths = ["/proxy/system_stats", "/proxy/object_info/AstroPhotoFileSource"]
            if storage_status is not None:
                expected["astrophoto_loaded"] = True
                expected["storage_status"] = storage_status
                expected_paths.append("/proxy/astrophoto/v1/status")
                if storage_status == "not_open":
                    expected["next_action"] = "Open the AstroPhoto panel in ComfyUI."
            assert result.structured_content == expected
            assert paths == expected_paths
    asyncio.run(exercise())


@pytest.mark.parametrize("failure", ["404", "500", "disconnect", "timeout", "invalid-json", "wrong-shape"])
def test_diagnostic_failures_are_mcp_errors(failure):
    def handler(request):
        if failure == "disconnect":
            raise httpx.ConnectError("disconnected", request=request)
        if failure == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if failure == "invalid-json":
            return httpx.Response(200, text="not JSON")
        if failure == "wrong-shape":
            return httpx.Response(200, json=[])
        return httpx.Response(int(failure))

    async def exercise():
        async with Client(create_server("http://comfy.test", transport=httpx.MockTransport(handler))) as client:
            result = await client.call_tool("connection_status", {}, raise_on_error=False)
            assert result.is_error
    asyncio.run(exercise())
