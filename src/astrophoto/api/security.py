"""Storage uses a direct, single-user loopback deployment boundary."""

from ipaddress import ip_address
from urllib.parse import urlsplit

from aiohttp import web

RUNTIME_VERIFIED = web.RequestKey("astrophoto_runtime_verified", bool)


def loopback(address):
    if address == "localhost":
        return True
    try:
        ip = ip_address(address)
        return ip.is_loopback or bool(getattr(ip, "ipv4_mapped", None) and ip.ipv4_mapped.is_loopback)
    except ValueError:
        return False


def trusted_deployment(args):
    return (bool(getattr(args, "listen", None))
            and all(loopback(item.strip()) for item in args.listen.split(","))
            and not getattr(args, "multi_user", False) and not getattr(args, "enable_cors_header", None))


def direct_local_request(request, runtime):
    if not runtime.trusted_local or not loopback(request.remote or ""):
        return False
    if (request.headers.get("Sec-Fetch-Site") not in (None, "same-origin")
            or any(name.lower() == "forwarded" or name.lower().startswith("x-forwarded-") for name in request.headers)):
        return False
    try:
        host = urlsplit(f"//{request.host}")
        if not loopback(host.hostname or "") or host.username or host.path:
            return False
        origin = request.headers.get("Origin")
        return origin is None or origin == f"{request.scheme}://{request.host}"
    except ValueError:
        return False



def authorize_storage_operation(request, runtime):
    return direct_local_request(request, runtime) and (
        request.headers.get("Sec-Fetch-Site") == "same-origin"
        or request.headers.get("Origin") is not None
        or request.headers.get("X-AstroPhoto-Local") == "1"
    )


def authorize_equipment_request(request, runtime):
    return direct_local_request(request, runtime) and (
        request.headers.get("X-AstroPhoto-Local") == "1"
        or (request.headers.get("Origin") is None and request.headers.get("Sec-Fetch-Site") is None)
    )


def is_agent(request):
    return request.headers.get("X-AstroPhoto-Agent") == "1"


def authorize_storage_open(request, runtime):
    return (direct_local_request(request, runtime) and not is_agent(request)
            and (request.headers.get("Sec-Fetch-Site") == "same-origin"
                 or request.headers.get("Origin") is not None))


def authorize_library(request, runtime):
    if not direct_local_request(request, runtime):
        return False
    if is_agent(request):
        return not request.headers.get("Origin") and not request.headers.get("Sec-Fetch-Site")
    return request.headers.get("Sec-Fetch-Site") == "same-origin" and request.headers.get("X-AstroPhoto-Local") == "1"


def authorize_diagnostics_read(request, runtime):
    """Diagnostic reads accept a same-origin browser or the verified built-in MCP."""
    return authorize_storage_open(request, runtime) or bool(request.get(RUNTIME_VERIFIED))


def authorize_diagnostics_write(request, runtime):
    """Diagnostic export and browser reports come only from the same-origin UI."""
    return authorize_storage_open(request, runtime)


# Direct uploads share the library trust boundary. Their additional caller
# restriction is checked after decoding the request envelope.
REQUEST_POLICIES = {
    "public": (lambda _request, _runtime: True, "UNAUTHORIZED_STORAGE_OPERATION"),
    "storage": (authorize_storage_operation, "UNAUTHORIZED_STORAGE_OPERATION"),
    "storage_open": (authorize_storage_open, "UNAUTHORIZED_STORAGE_OPERATION"),
    "diagnostics_read": (authorize_diagnostics_read, "UNAUTHORIZED_STORAGE_OPERATION"),
    "diagnostics_write": (authorize_diagnostics_write, "UNAUTHORIZED_STORAGE_OPERATION"),
    "equipment": (authorize_equipment_request, "UNAUTHORIZED_EQUIPMENT_OPERATION"),
    "library": (authorize_library, "UNAUTHORIZED_LIBRARY_OPERATION"),
    "direct": (authorize_library, "UNAUTHORIZED_LIBRARY_OPERATION"),
}
