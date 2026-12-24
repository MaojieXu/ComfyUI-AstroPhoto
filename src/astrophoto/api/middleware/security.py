"""Deployment and request checks for direct, single-user loopback access."""

import re
from dataclasses import dataclass
from enum import StrEnum
from ipaddress import ip_address
from urllib.parse import urlsplit

from aiohttp import web

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, OperationFailureEvidence

RUNTIME_HEADER = "X-AstroPhoto-Runtime-ID"
INSTANCE_HEADER = "X-AstroPhoto-Instance-ID"


class CallerKind(StrEnum):
    BROWSER = "browser"
    AGENT = "agent"


class BrowserTarget(StrEnum):
    DISCOVERY = "discovery"
    RUNTIME = "runtime"
    STORAGE = "storage"


class AccessPolicy(StrEnum):
    PUBLIC = "public"
    LOCAL = "local"
    STORAGE = "storage"
    SAME_ORIGIN = "same_origin"
    EQUIPMENT = "equipment"
    LIBRARY = "library"
    DIRECT = "direct"
    CANVAS_SOCKET = "canvas_socket"
    CANVAS_AGENT = "canvas_agent"
    MCP_RETRY = "mcp_retry"


def loopback(address: str) -> bool:
    if address.lower() == "localhost":
        return True
    try:
        ip = ip_address(address)
    except ValueError:
        return False
    mapped = getattr(ip, "ipv4_mapped", None)
    return ip.is_loopback or (mapped is not None and mapped.is_loopback)


def trusted_deployment(listen: str, *, multi_user: bool, enable_cors_header: str | None) -> bool:
    return bool(listen) and not multi_user and not enable_cors_header and all(loopback(item.strip()) for item in listen.split(","))


def direct_local_request(request: web.Request, trusted_local: bool) -> bool:
    headers = request.headers
    if not trusted_local or not loopback(request.remote or ""):
        return False
    if any(key.lower() == "forwarded" or key.lower().startswith("x-forwarded-") for key in headers):
        return False
    if any(len(headers.getall(key, [])) > 1 for key in ("Host", "Origin", "Sec-Fetch-Site", "X-AstroPhoto-Local", "X-AstroPhoto-Agent")):
        return False
    host = headers.get("Host", "")
    if not re.fullmatch(r"(?:[A-Za-z0-9.]+|\[[0-9a-fA-F:.]+\])(?::[0-9]+)?", host):
        return False
    try:
        parsed = urlsplit("//" + host)
        if not loopback(parsed.hostname or "") or parsed.port == 0:
            return False
    except ValueError:
        return False
    origin = headers.get("Origin")
    return headers.get("Sec-Fetch-Site") in (None, "same-origin") and (origin is None or origin == f"{request.scheme}://{host}")


def _allowed(request: web.Request, policy: AccessPolicy, agent: bool) -> bool:
    headers = request.headers
    local = headers.get("X-AstroPhoto-Local") == "1"
    same = headers.get("Sec-Fetch-Site") == "same-origin"
    origin = "Origin" in headers
    browser = same or origin
    if agent and browser:
        return False
    match policy:
        case AccessPolicy.LOCAL:
            return True
        case AccessPolicy.STORAGE:
            return browser or local
        case AccessPolicy.SAME_ORIGIN:
            return browser and not agent
        case AccessPolicy.EQUIPMENT:
            return local or not browser
        case AccessPolicy.DIRECT | AccessPolicy.LIBRARY:
            return (agent or (same and local)) and (policy != AccessPolicy.DIRECT or "Authorization" not in headers)
        case AccessPolicy.CANVAS_SOCKET:
            return origin and not agent
        case AccessPolicy.CANVAS_AGENT:
            return agent and not browser
        case AccessPolicy.MCP_RETRY:
            return same and not agent
        case _:
            return False


_DENIED = {
    AccessPolicy.EQUIPMENT: ApplicationErrorCode.UNAUTHORIZED_EQUIPMENT_OPERATION,
    AccessPolicy.LIBRARY: ApplicationErrorCode.UNAUTHORIZED_LIBRARY_OPERATION,
    AccessPolicy.DIRECT: ApplicationErrorCode.UNAUTHORIZED_LIBRARY_OPERATION,
    AccessPolicy.CANVAS_AGENT: ApplicationErrorCode.UNAUTHORIZED_CANVAS_OPERATION,
    AccessPolicy.CANVAS_SOCKET: ApplicationErrorCode.UNAUTHORIZED_CANVAS_OPERATION,
}


@dataclass(frozen=True, slots=True)
class Caller:
    agent: bool
    peer: str
    expected_instance: str | None
    echo_runtime: bool


def _identity(request: web.Request, header: str) -> str | None:
    values = request.headers.getall(header, [])
    if not values:
        return None
    if len(values) != 1 or not values[0]:
        raise AstroPhotoError(
            ApplicationErrorCode.TARGET_INSTANCE_MISMATCH, diagnostic=OperationFailureEvidence("check_identity", "invalid_header")
        )
    return values[0]


def authorize(
    request: web.Request,
    policy: AccessPolicy,
    *,
    trusted_local: bool,
    runtime_id: str,
    caller: CallerKind | None = None,
    target: BrowserTarget | None = None,
) -> Caller:
    direct = direct_local_request(request, trusted_local)
    agent = request.headers.get("X-AstroPhoto-Agent") == "1"
    # The caller restriction only narrows a domain policy. It never grants access.
    allowed = policy == AccessPolicy.PUBLIC or (direct and _allowed(request, policy, agent))
    if caller is not None:
        allowed = allowed and direct and agent == (caller == CallerKind.AGENT)
    if target is not None:
        allowed = allowed and direct and request.headers.get("X-AstroPhoto-Local") == "1" and "X-AstroPhoto-Agent" not in request.headers
    if not allowed:
        raise AstroPhotoError(
            _DENIED.get(policy, ApplicationErrorCode.UNAUTHORIZED_STORAGE_OPERATION),
            diagnostic=OperationFailureEvidence("authorize", "denied"),
        )
    expected = _identity(request, RUNTIME_HEADER)
    if target in (BrowserTarget.RUNTIME, BrowserTarget.STORAGE) and expected is None:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    if expected is not None and expected != runtime_id:
        raise AstroPhotoError(
            ApplicationErrorCode.TARGET_INSTANCE_MISMATCH, diagnostic=OperationFailureEvidence("check_runtime", "runtime_mismatch")
        )
    instance = _identity(request, INSTANCE_HEADER)
    if target == BrowserTarget.STORAGE and instance is None:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    return Caller(agent, request.remote or "", instance, direct and expected is not None)
