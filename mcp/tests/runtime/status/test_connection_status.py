import asyncio

import httpx
import pytest
from fastmcp import Client

from astrophoto_mcp.server import create_server

STORAGE_CASES = [
    ("not_open", None),
    ("opening", None),
    ("waiting_retry", None),
    ("waiting_user", "DATABASE_MISSING"),
    ("ready", None),
    ("resetting", None),
    ("degraded", "INTERNAL_STORAGE_ERROR"),
    ("closing", None),
    ("closed", None),
]


def _host_payload(status, error=None):
    return {
        "extension": {"id": "ComfyUI_AstroPhoto"}, "runtime": {"routes_registered": True},
        "data_home": "fixture-data", "storage_instance_id": "fixture-instance",
        "storage": {"status": status, **({"error": {"code": error}} if error else {})},
    }


@pytest.mark.parametrize(("status", "error", "step", "opens_panel"), [
    ("not_open", None, "Open the AstroPhoto panel", True),
    ("opening", None, "Wait", False),
    ("waiting_retry", None, "automatically", False),
    ("waiting_user", "DATABASE_MISSING", "recovery", True),
    ("ready", None, None, False),
    ("resetting", None, "data reset", False),
    ("degraded", "INTERNAL_STORAGE_ERROR", "storage error", True),
    ("closing", None, "restarts", False),
    ("closed", None, "restart", True),
])
def test_connection_status_reports_host_and_storage(status, error, step, opens_panel):
    paths = []

    def handler(request):
        path = request.url.path
        paths.append(path)
        if path.endswith("/astrophoto/v1/status"):
            return httpx.Response(200, json=_host_payload(status, error))
        data = {"system": {"os": "test"}} if path.endswith("system_stats") else {"AstroPhotoFileSource": {}}
        return httpx.Response(200, json=data)

    async def exercise():
        server = create_server("http://127.0.0.1/proxy", transport=httpx.MockTransport(handler))
        async with Client(server) as client:
            result = await client.call_tool("connection_status", {})
            assert not result.is_error
            content = dict(result.structured_content)
            action = content.pop("next_action", None)
            expected = {
                "reachable": True, "extension_registered": True, "system": {"os": "test"},
                "source": "bound", "address": "http://127.0.0.1/proxy/",
                "astrophoto_loaded": True, "storage_status": status,
            }
            if error is not None:
                expected["storage_error"] = error
            assert content == expected
            if step is None:
                assert action is None
            else:
                assert step in action
                assert ("open the astrophoto panel" in action.lower()) is opens_panel
            if status == "not_open":
                assert action == "Open the AstroPhoto panel in ComfyUI."
            assert paths == [
                "/proxy/system_stats", "/proxy/object_info/AstroPhotoFileSource", "/proxy/astrophoto/v1/status",
            ]
    asyncio.run(exercise())


@pytest.mark.parametrize(("status", "error"), STORAGE_CASES)
def test_bound_session_reports_the_same_storage_fields(status, error):
    payload = _host_payload(status, error)

    def handler(request):
        if request.url.path.endswith("/astrophoto/v1/status"):
            return httpx.Response(200, json=payload, headers={"X-AstroPhoto-Runtime-ID": "fixture-host"})
        data = {"system": {}} if request.url.path.endswith("system_stats") else {"AstroPhotoFileSource": {}}
        return httpx.Response(200, json=data)

    async def exercise():
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler))) as loopback:
            unbound = (await loopback.call_tool("connection_status", {})).structured_content
        async with Client(create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler),
                                       host_instance_id="fixture-host")) as bound:
            content = (await bound.call_tool("connection_status", {})).structured_content
        fields = ("storage_status", "next_action", "storage_error")
        assert {key: content[key] for key in fields if key in content} == {
            key: unbound[key] for key in fields if key in unbound
        }
        assert content["storage_status"] == status
        assert ("next_action" in content) is (status != "ready")
    asyncio.run(exercise())


def test_unregistered_loopback_host_does_not_claim_a_storage_phase():
    def handler(request):
        if request.url.path.endswith("/astrophoto/v1/status"):
            return httpx.Response(200, json={"extension": {"id": "Other"}, "runtime": {"routes_registered": False}})
        data = {"system": {}} if request.url.path.endswith("system_stats") else {}
        return httpx.Response(200, json=data)

    async def exercise():
        server = create_server("http://127.0.0.1/proxy", transport=httpx.MockTransport(handler))
        async with Client(server) as client:
            result = await client.call_tool("connection_status", {})
            assert not result.is_error
            assert result.structured_content == {
                "reachable": True, "extension_registered": False, "system": {},
                "source": "bound", "address": "http://127.0.0.1/proxy/", "astrophoto_loaded": False,
            }
    asyncio.run(exercise())


def test_bound_session_without_storage_report_is_not_reported_as_not_open():
    def handler(request):
        return httpx.Response(200, headers={"X-AstroPhoto-Runtime-ID": "fixture-host"}, json={
            "extension": {"id": "ComfyUI_AstroPhoto"}, "runtime": {"routes_registered": True},
            "data_home": None, "storage_instance_id": None,
        })

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler),
                               host_instance_id="fixture-host")
        async with Client(server) as client:
            result = await client.call_tool("connection_status", {})
            assert not result.is_error
            assert result.structured_content == {
                "source": "bound", "address": "http://127.0.0.1:8188/", "reachable": True,
                "extension_registered": True, "astrophoto_loaded": True,
            }
            assert "storage_status" not in result.structured_content
            assert "next_action" not in result.structured_content
    asyncio.run(exercise())


def test_bound_session_reports_unreachable_host_without_a_storage_phase():
    def handler(request):
        raise httpx.ConnectError("disconnected", request=request)

    async def exercise():
        server = create_server("http://127.0.0.1:8188", transport=httpx.MockTransport(handler),
                               host_instance_id="fixture-host")
        async with Client(server) as client:
            result = await client.call_tool("connection_status", {})
            assert not result.is_error
            assert result.structured_content == {
                "source": "bound", "address": "http://127.0.0.1:8188/", "reachable": False,
                "extension_registered": False, "astrophoto_loaded": False,
            }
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
