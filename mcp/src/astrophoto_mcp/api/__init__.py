"""Adapters for public HTTP APIs; no ComfyUI internal imports."""

from ipaddress import ip_address
from uuid import UUID

import httpx
from fastmcp.exceptions import ToolError

PREFIX = "astrophoto/v1/"


def direct_url(base_url):
    url = httpx.URL(base_url)
    if url.host == "localhost":
        return url.path == "/"
    try:
        return ip_address(url.host).is_loopback and url.path == "/"
    except ValueError:
        return False


def canonical_id(value):
    try:
        if isinstance(value, str) and len(value) == 36 and str(UUID(value)) == value:
            return value
    except ValueError:
        pass
    raise ToolError("INVALID_REQUEST: expected a canonical UUID")


def safe_fields(details):
    """Return the bounded field/reason map of a validation error without leaking secrets."""
    fields = details.get("fields") if isinstance(details, dict) else None
    if not isinstance(fields, dict):
        return {}
    result = {}
    for key, value in list(fields.items())[:12]:
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        if not 0 < len(key) <= 40 or not 0 < len(value) <= 40:
            continue
        if not all(character.isalnum() or character in "_.-" for character in key + value):
            continue
        result[key] = value
    return result
