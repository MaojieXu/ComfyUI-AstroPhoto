"""Current status tools; no planned capabilities are advertised."""

import httpx
from fastmcp import Context, FastMCP
from fastmcp.tools import ToolResult

from .. import __version__
from ..clients.comfy import diagnose
from ..clients.status import inspect_host
from ..config import loopback_url


def register_status(mcp: FastMCP, base_url: str, *,
                    transport: httpx.AsyncBaseTransport | None = None, session=None) -> None:
    @mcp.tool(output_schema={
        "additionalProperties": {"type": "string"}, "title": "versionDictOutput", "type": "object",
    })
    def version() -> dict[str, str]:
        """Return the installed MCP package version (not the remote extension version)."""
        return {"name": "astrophoto-mcp", "version": __version__}

    @mcp.tool(output_schema={"type": "object", "additionalProperties": True})
    async def connection_status(ctx: Context) -> ToolResult:
        """Report the status of this MCP service’s bound ComfyUI host."""
        if session is not None and session.host_instance_id is not None:
            reachable, status = await inspect_host(base_url, transport, session=session)
            result = {"source": "bound", "address": base_url, "reachable": reachable,
                      "extension_registered": bool(status and status.registered),
                      "astrophoto_loaded": bool(status and status.registered)}
            if status is not None and status.storage is not None:
                result["storage_status"] = status.library_status
                if status.library_status != "ready":
                    result["next_action"] = "Open the AstroPhoto panel in ComfyUI."
                if status.storage.error_code is not None:
                    result["storage_error"] = status.storage.error_code
            return ToolResult(structured_content=result)
        result = await diagnose(base_url, transport=transport, session=session)
        result.update(source="bound", address=base_url)
        if loopback_url(base_url):
            _, status = await inspect_host(base_url, transport, session=session)
            result["astrophoto_loaded"] = status is not None and status.registered
            if status is not None and status.registered and status.storage is not None:
                result["storage_status"] = status.library_status
                if status.library_status != "ready":
                    result["next_action"] = "Open the AstroPhoto panel in ComfyUI."
                if status.storage.error_code is not None:
                    result["storage_error"] = status.storage.error_code
        return ToolResult(structured_content=result)
