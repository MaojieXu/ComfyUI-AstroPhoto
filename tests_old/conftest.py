"""Extension fixtures with explicit, isolated ComfyUI host substitutes."""

from contextvars import ContextVar

import pytest

from tests.support.host_doubles import extension, source_path  # noqa: F401


@pytest.fixture(autouse=True)
def observe_mcp_calls(request, monkeypatch):
    """Record protocol returns in JUnit and reject extension HTTP from their call context."""
    if request.path.parent.name != "integration" and "mcp" not in request.path.parts:
        return

    import aiohttp
    import httpx

    from astrophoto.mcp.runtime.runlog import ToolRunLog

    current = ContextVar("active_mcp_tool", default=None)
    invoke = ToolRunLog.on_call_tool
    send_httpx = httpx.AsyncClient.send
    send_aiohttp = aiohttp.ClientRequest.send

    async def observe(self, context, call_next):
        name = context.message.name
        token = current.set(name)
        try:
            result = await invoke(self, context, call_next)
            if not getattr(result, "is_error", False):
                request.node.user_properties.append(("mcp_returned", name))
            return result
        finally:
            current.reset(token)

    def check(path):
        if current.get() and ("/astrophoto/v1/" in path or "/astrophoto-instance/" in path):
            pytest.fail(f"{current.get()} called an extension HTTP route: {path}")

    async def client_send(self, outgoing, *args, **kwargs):
        check(outgoing.url.path)
        return await send_httpx(self, outgoing, *args, **kwargs)

    async def request_send(self, *args, **kwargs):
        check(self.url.path)
        return await send_aiohttp(self, *args, **kwargs)

    monkeypatch.setattr(ToolRunLog, "on_call_tool", observe)
    monkeypatch.setattr(httpx.AsyncClient, "send", client_send)
    monkeypatch.setattr(aiohttp.ClientRequest, "send", request_send)
