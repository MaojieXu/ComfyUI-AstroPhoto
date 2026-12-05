"""Configuration shared by the CLI and Python callers."""

from ipaddress import ip_address

import httpx

HTTP_TIMEOUT = 10.0


def resolve_comfy_url(base_url: str) -> str:
    """Validate the host-provided base URL and retain its path."""
    raw = base_url.strip()
    # Query/fragment/auth are not base-path configuration. Reject them instead
    # of silently sending requests to a different target than the user intended.
    if not raw or any(char.isspace() for char in raw) or any(char in raw for char in "\\?#"):
        raise ValueError("ComfyUI URL must be an HTTP(S) base URL without whitespace, query or fragment")
    try:
        url = httpx.URL(raw)
    except (httpx.InvalidURL, ValueError) as exc:
        raise ValueError("Invalid ComfyUI URL") from exc
    if url.scheme not in {"http", "https"} or not url.host:
        raise ValueError("ComfyUI URL requires http:// or https:// and a hostname")
    if url.userinfo or (url.port is not None and not 1 <= url.port <= 65535):
        raise ValueError("ComfyUI URL must not contain credentials and must use a valid port")
    return str(url).rstrip("/") + "/"


def direct_url(base_url):
    return httpx.URL(base_url).path == "/" and loopback_url(base_url)


def loopback_url(base_url):
    url = httpx.URL(base_url)
    if url.host == "localhost":
        return True
    try:
        return ip_address(url.host).is_loopback
    except ValueError:
        return False
