"""Bind MCP handles to the storage instance this host currently serves."""

from fastmcp.exceptions import ToolError

# Guidance follows the lifecycle phase so automatic retries are not reported as a manual action.
NEXT_ACTION = {
    "not_open": "Open the AstroPhoto panel in ComfyUI.",
    "opening": "Wait for the AstroPhoto library to finish opening, then check connection status again.",
    "waiting_retry": "AstroPhoto retries opening the library automatically; wait, then check connection status again.",
    "waiting_user": "Open the AstroPhoto panel in ComfyUI and follow the storage error and recovery actions there.",
    "resetting": "Wait for the AstroPhoto data reset to finish, then check connection status again.",
    "degraded": "Open the AstroPhoto panel in ComfyUI and check the storage error.",
    "closing": "The ComfyUI host is shutting down; check connection status after it restarts.",
    "closed": "The ComfyUI host closed the AstroPhoto library; restart ComfyUI and open the AstroPhoto panel.",
}


def next_action(status):
    """Return the actionable step for a storage lifecycle status, if one applies."""
    return NEXT_ACTION.get(status)


async def target_binding(services):
    """Return [host address, storage instance] for the bound host, refusing an unavailable library."""
    if services is None:
        raise ToolError("HOST_NOT_BOUND: this tool is not available on a host that shares its business service")
    snapshot = await services.binding()
    if snapshot["registered"] and snapshot["storage_instance_id"]:
        return [snapshot["base_url"], snapshot["storage_instance_id"]]
    raise ToolError(f"INSTANCE_UNAVAILABLE: {unavailable_reason(snapshot['registered'], snapshot['phase'])}")


def canvas_binding(services):
    """Return the canvas capability this host shares with its own MCP listener."""
    if services is None or services.canvas is None:
        raise ToolError("HOST_NOT_BOUND: this host does not share canvas control with MCP; "
                        "run ComfyUI locally with a single user and open a workflow page")
    return services.canvas


def unavailable_reason(registered, phase):
    """Explain why a bound host cannot serve business calls, keeping the existing wording."""
    if not registered:
        return "the AstroPhoto extension is not registered on this ComfyUI host; check the extension"
    return next_action(phase) or "the AstroPhoto library is not ready"
