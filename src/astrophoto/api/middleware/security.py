"""Deployment and request checks for direct, single-user loopback access."""

import re
from dataclasses import dataclass
from enum import StrEnum
from ipaddress import ip_address
from urllib.parse import urlsplit

from aiohttp import web

from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError, OperationFailureEvidence

RUNTIME_IDENTIFIER_HEADER = "X-AstroPhoto-Runtime-ID"
INSTANCE_IDENTIFIER_HEADER = "X-AstroPhoto-Instance-ID"


class CallerAccessKind(StrEnum):
    """Classify whether one request acts for the browser or an agent."""

    BROWSER = "browser"
    AGENT = "agent"


class BrowserTargetKind(StrEnum):
    """Classify the browser target required by one HTTP route."""

    DISCOVERY = "discovery"
    RUNTIME = "runtime"
    STORAGE = "storage"


class RequestAccessPolicy(StrEnum):
    """Classify the deployment policy guarding one HTTP route."""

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


def is_loopback_address(peer_address_text: str) -> bool:
    """Return whether one host address identifies the loopback interface.

    Args:
        peer_address_text: Host name or IP address text to classify.

    Returns:
        True when the address is localhost or a loopback IP address.
    """
    if peer_address_text.lower() == "localhost":
        return True
    try:
        parsed_ip_address = ip_address(peer_address_text)
    except ValueError:
        return False
    mapped_ipv4_address = getattr(parsed_ip_address, "ipv4_mapped", None)
    return parsed_ip_address.is_loopback or (mapped_ipv4_address is not None and mapped_ipv4_address.is_loopback)


def is_trusted_local_deployment(
    listen_address_text: str,
    *,
    is_multi_user_deployment: bool,
    configured_cors_header: str | None,
) -> bool:
    """Return whether host settings satisfy trusted single-user loopback deployment.

    Args:
        listen_address_text: Comma-separated host listener address configuration.
        is_multi_user_deployment: Whether the host exposes multi-user operation.
        configured_cors_header: Configured CORS header value, if any.

    Returns:
        True only for a non-empty local listener without multi-user or CORS access.
    """
    return (
        bool(listen_address_text)
        and not is_multi_user_deployment
        and not configured_cors_header
        and all(is_loopback_address(listen_host_part.strip()) for listen_host_part in listen_address_text.split(","))
    )


def is_direct_local_request(incoming_http_request: web.Request, is_trusted_local_host: bool) -> bool:
    """Return whether one request came directly from a trusted loopback browser.

    Args:
        incoming_http_request: Incoming aiohttp request to inspect safely.
        is_trusted_local_host: Whether the host deployment is trusted and local.

    Returns:
        True when request host, origin, and forwarding headers show direct loopback use.
    """
    http_request_headers = incoming_http_request.headers
    if not is_trusted_local_host or not is_loopback_address(incoming_http_request.remote or ""):
        return False
    if any(
        request_header_name.lower() == "forwarded" or request_header_name.lower().startswith("x-forwarded-")
        for request_header_name in http_request_headers
    ):
        return False
    protected_header_names = (
        "Host",
        "Origin",
        "Sec-Fetch-Site",
        "X-AstroPhoto-Local",
        "X-AstroPhoto-Agent",
    )
    if any(len(http_request_headers.getall(protected_header_name, [])) > 1 for protected_header_name in protected_header_names):
        return False
    host_header_value = http_request_headers.get("Host", "")
    if not re.fullmatch(r"(?:[A-Za-z0-9.]+|\[[0-9a-fA-F:.]+\])(?::[0-9]+)?", host_header_value):
        return False
    try:
        parsed_host_url = urlsplit("//" + host_header_value)
        if not is_loopback_address(parsed_host_url.hostname or "") or parsed_host_url.port == 0:
            return False
    except ValueError:
        return False
    origin_header_value = http_request_headers.get("Origin")
    return http_request_headers.get("Sec-Fetch-Site") in (
        None,
        "same-origin",
    ) and (origin_header_value is None or origin_header_value == f"{incoming_http_request.scheme}://{host_header_value}")


def _is_access_policy_allowed(
    incoming_http_request: web.Request,
    request_access_policy: RequestAccessPolicy,
    is_agent_caller: bool,
) -> bool:
    """Return whether one caller marker is allowed by a non-public policy.

    Args:
        incoming_http_request: Incoming aiohttp request carrying caller markers.
        request_access_policy: Domain policy to evaluate for this request.
        is_agent_caller: Whether the request carries the agent marker.

    Returns:
        True when caller markers satisfy the requested policy.
    """
    http_request_headers = incoming_http_request.headers
    has_local_marker = http_request_headers.get("X-AstroPhoto-Local") == "1"
    is_same_origin_fetch = http_request_headers.get("Sec-Fetch-Site") == "same-origin"
    has_origin_header = "Origin" in http_request_headers
    is_browser_request = is_same_origin_fetch or has_origin_header
    if is_agent_caller and is_browser_request:
        return False
    match request_access_policy:
        case RequestAccessPolicy.LOCAL:
            return True
        case RequestAccessPolicy.STORAGE:
            return is_browser_request or has_local_marker
        case RequestAccessPolicy.SAME_ORIGIN:
            return is_browser_request and not is_agent_caller
        case RequestAccessPolicy.EQUIPMENT:
            return has_local_marker or not is_browser_request
        case RequestAccessPolicy.DIRECT | RequestAccessPolicy.LIBRARY:
            return (is_agent_caller or (is_same_origin_fetch and has_local_marker)) and (
                request_access_policy != RequestAccessPolicy.DIRECT or "Authorization" not in http_request_headers
            )
        case RequestAccessPolicy.CANVAS_SOCKET:
            return has_origin_header and not is_agent_caller
        case RequestAccessPolicy.CANVAS_AGENT:
            return is_agent_caller and not is_browser_request
        case RequestAccessPolicy.MCP_RETRY:
            return is_same_origin_fetch and not is_agent_caller
        case _:
            return False


DENIED_ERROR_CODE_BY_POLICY = {
    RequestAccessPolicy.EQUIPMENT: ApplicationErrorCode.UNAUTHORIZED_EQUIPMENT_OPERATION,
    RequestAccessPolicy.LIBRARY: ApplicationErrorCode.UNAUTHORIZED_LIBRARY_OPERATION,
    RequestAccessPolicy.DIRECT: ApplicationErrorCode.UNAUTHORIZED_LIBRARY_OPERATION,
    RequestAccessPolicy.CANVAS_AGENT: ApplicationErrorCode.UNAUTHORIZED_CANVAS_OPERATION,
    RequestAccessPolicy.CANVAS_SOCKET: ApplicationErrorCode.UNAUTHORIZED_CANVAS_OPERATION,
}


@dataclass(frozen=True, slots=True)
class RequestCallerIdentity:
    """Carry authenticated caller markers and identity expectations for one request."""

    is_agent_caller: bool
    peer_address_text: str
    expected_instance_identifier: str | None
    should_echo_runtime_identifier: bool


def _read_identity_header(incoming_http_request: web.Request, identity_header_name: str) -> str | None:
    """Read one non-duplicated optional identity header from a request.

    Args:
        incoming_http_request: Incoming aiohttp request carrying identity headers.
        identity_header_name: Header name whose value must be singular if present.

    Returns:
        The single non-empty header value, or None when the header is absent.
    """
    identity_header_values = incoming_http_request.headers.getall(identity_header_name, [])
    if not identity_header_values:
        return None
    if len(identity_header_values) != 1 or not identity_header_values[0]:
        raise AstroPhotoError(
            ApplicationErrorCode.TARGET_INSTANCE_MISMATCH,
            failure_diagnostic_evidence=OperationFailureEvidence("check_identity", "invalid_header"),
        )
    return identity_header_values[0]


def check_http_request_access(
    incoming_http_request: web.Request,
    request_access_policy: RequestAccessPolicy,
    *,
    is_trusted_local_host: bool,
    application_runtime_id: str,
    caller_kind_requirement: CallerAccessKind | None = None,
    target_kind_requirement: BrowserTargetKind | None = None,
) -> RequestCallerIdentity:
    """Authorize one HTTP request and return its validated caller identity.

    Args:
        incoming_http_request: Incoming aiohttp request whose markers are checked.
        request_access_policy: Deployment and domain access policy to enforce.
        is_trusted_local_host: Whether the host deployment is trusted and local.
        application_runtime_id: Runtime identifier expected in the request header.
        caller_kind_requirement: Optional exact browser or agent caller requirement.
        target_kind_requirement: Optional browser target required by the route.

    Returns:
        Validated caller identity with runtime echo and instance expectations.
    """
    is_direct_local = is_direct_local_request(incoming_http_request, is_trusted_local_host)
    has_agent_header = incoming_http_request.headers.get("X-AstroPhoto-Agent") == "1"
    # The caller restriction only narrows a domain policy. It never grants access.
    is_request_allowed = request_access_policy == RequestAccessPolicy.PUBLIC or (
        is_direct_local and _is_access_policy_allowed(incoming_http_request, request_access_policy, has_agent_header)
    )
    if caller_kind_requirement is not None:
        is_request_allowed = (
            is_request_allowed and is_direct_local and has_agent_header == (caller_kind_requirement == CallerAccessKind.AGENT)
        )
    if target_kind_requirement is not None:
        is_request_allowed = (
            is_request_allowed
            and is_direct_local
            and incoming_http_request.headers.get("X-AstroPhoto-Local") == "1"
            and "X-AstroPhoto-Agent" not in incoming_http_request.headers
        )
    if not is_request_allowed:
        raise AstroPhotoError(
            DENIED_ERROR_CODE_BY_POLICY.get(
                request_access_policy,
                ApplicationErrorCode.UNAUTHORIZED_STORAGE_OPERATION,
            ),
            failure_diagnostic_evidence=OperationFailureEvidence("authorize", "denied"),
        )
    expected_runtime_identifier = _read_identity_header(incoming_http_request, RUNTIME_IDENTIFIER_HEADER)
    if target_kind_requirement in (BrowserTargetKind.RUNTIME, BrowserTargetKind.STORAGE) and expected_runtime_identifier is None:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    if expected_runtime_identifier is not None and expected_runtime_identifier != application_runtime_id:
        raise AstroPhotoError(
            ApplicationErrorCode.TARGET_INSTANCE_MISMATCH,
            failure_diagnostic_evidence=OperationFailureEvidence("check_runtime", "runtime_mismatch"),
        )
    requested_instance_identifier = _read_identity_header(incoming_http_request, INSTANCE_IDENTIFIER_HEADER)
    if target_kind_requirement == BrowserTargetKind.STORAGE and requested_instance_identifier is None:
        raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    return RequestCallerIdentity(
        has_agent_header,
        incoming_http_request.remote or "",
        requested_instance_identifier,
        is_direct_local and expected_runtime_identifier is not None,
    )
