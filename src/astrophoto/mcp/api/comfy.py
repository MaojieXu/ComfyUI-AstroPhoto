"""Interpret the official ComfyUI diagnostic endpoints."""

import httpx

from ..config import HTTP_TIMEOUT, resolve_comfy_url


async def fetch_status(client: httpx.AsyncClient) -> dict:
    # Relative request paths preserve a configured reverse-proxy prefix.
    stats = await client.get("system_stats")
    stats.raise_for_status()
    info = await client.get("object_info/AstroPhotoFileSource")
    info.raise_for_status()
    stats_data, node_data = stats.json(), info.json()
    if not isinstance(stats_data, dict) or not isinstance(node_data, dict):
        raise ValueError("ComfyUI diagnostic endpoints must return JSON objects")
    system = stats_data.get("system", {})
    if not isinstance(system, dict):
        raise ValueError("ComfyUI system_stats.system must be a JSON object")
    return {
        "reachable": True,
        "extension_registered": "AstroPhotoFileSource" in node_data,
        "system": system,
    }


async def diagnose(base_url: str, *, transport: httpx.AsyncBaseTransport | None = None) -> dict:
    """Probe system stats and the stable node ID without running a workflow."""
    async with httpx.AsyncClient(base_url=resolve_comfy_url(base_url), transport=transport,
                                 trust_env=False, follow_redirects=False, timeout=HTTP_TIMEOUT) as client:
        return await fetch_status(client)
