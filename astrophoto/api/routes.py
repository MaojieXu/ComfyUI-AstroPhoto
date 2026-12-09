"""Route registration on ComfyUI's own RouteTableDef."""

from time import monotonic
from typing import TYPE_CHECKING
from uuid import uuid4

from aiohttp import web

from ..api.errors import storage_error_response
from ..core.errors import FailureEvidence, StorageError
from ..storage.routes import storage_routes
from ..system.routes import routes as status_routes
from ..system.runlog import Correlation, context, record
from ..workflow.canvas.routes import canvas_routes
from ..workflow.preview.routes import routes as preview_routes
from .contract import RouteSpec
from .dispatch import handler, native_handler
from .security import RUNTIME_VERIFIED, direct_local_request, is_agent

if TYPE_CHECKING:
    from ..host.bootstrap import Runtime

BASE = "/astrophoto/v1"
STATUS_PATH = f"{BASE}/status"
_PRIVATE_REJECTION_INTERVAL = 60.0
_private_rejections: dict[str, float] = {}
_PRIVATE_REJECTED = web.RequestKey("astrophoto_private_rejected", bool)


def contributed_routes(definitions, group, auth="storage", *, native=False):
    result = []
    for definition in definitions:
        if isinstance(definition, RouteSpec):
            result.append(definition)
        elif isinstance(definition, tuple) and len(definition) == 4:
            result.append(RouteSpec(*definition, group=group, auth=auth, typed=False, native=native,
                                    requires_storage=not native))
        else:
            raise TypeError(f"{group} route must use RouteSpec from {RouteSpec.__module__} or a native route tuple")
    return result


def route_specs(runtime):
    from ..assets.catalog.routes import routes as catalog_routes
    from ..assets.direct_imports.routes import routes as direct_routes
    from ..assets.imports.routes import routes as import_routes
    from ..assets.library.fits_routes import routes as fits_routes
    from ..assets.library.routes import routes as library_routes
    from ..assets.projects.routes import routes as project_routes
    from ..equipment.devices.routes import routes as device_routes
    from ..equipment.trains.routes import routes as train_routes

    from ..host.mcp_runtime import routes as mcp_routes

    specs = status_routes(runtime)
    specs.extend(contributed_routes(mcp_routes(runtime), "mcp", auth="public", native=True))
    specs.extend(storage_routes())
    specs.extend(import_routes())
    specs.extend(fits_routes())
    specs.extend(preview_routes(runtime))
    if runtime.processing_bundle is not None:
        specs.extend(contributed_routes(runtime.processing_bundle.routes(), "siril"))
    specs.extend(device_routes())
    specs.extend(train_routes())
    specs.extend(direct_routes())
    specs.extend(library_routes())
    # These literal project paths overlap the catalog's /{resource} routes.
    specs.extend(project_routes())
    specs.extend(catalog_routes())
    specs.extend(canvas_routes(runtime))
    return specs


def existing_runtime(routes) -> "Runtime | None":
    for route in routes:
        if getattr(route, "method", None) != "GET" or route.path != STATUS_PATH:
            continue
        runtime = getattr(route.handler, "astrophoto_runtime", None)
        if runtime is None:
            raise RuntimeError(f"Another handler already owns {STATUS_PATH}")
        return runtime
    return None


def register_routes(routes, runtime: "Runtime") -> "Runtime":
    previous = existing_runtime(routes)
    if previous is not None:
        previous.node_registered = runtime.node_registered
        return previous
    specs = route_specs(runtime)
    owned = {(route.method, route.path) for route in routes if hasattr(route, "method")}
    private_prefix = runtime.mcp_route_prefix if getattr(runtime, "mcp", None) is not None else None
    registrations = []
    for spec in specs:
        path = BASE + spec.path
        registrations.append((spec, path, False))
        if private_prefix and spec.group != "mcp" and spec.path != "/canvas/socket":
            registrations.append((spec, private_prefix + path, True))
    for spec, path, _private in registrations:
        key = (spec.method, path)
        if key in owned:
            raise RuntimeError(f"Another handler already owns {path}")
        owned.add(key)
    for spec, path, private in registrations:
        action = native_handler(runtime, spec) if spec.native else handler(runtime, spec)
        if private:
            original = action

            async def private_action(request, dispatch=original, spec=spec):
                if not _private_allowed(request, runtime):
                    return _private_rejection(runtime, spec, request)
                request[RUNTIME_VERIFIED] = True
                return await dispatch(request)

            action = private_action
        if path == STATUS_PATH:
            action.astrophoto_runtime = runtime
        action.astrophoto_route = spec
        routes.route(spec.method, path)(action)
    runtime.routes_registered = True
    return runtime


def _private_allowed(request, runtime) -> bool:
    """Accept only the built-in Agent binding: header identity plus no browser origin."""
    return (direct_local_request(request, runtime)
            and request.headers.getall("X-AstroPhoto-Agent", []) == ["1"]
            and request.headers.getall("X-AstroPhoto-Runtime-ID", []) == [runtime.runtime_instance_id]
            and request.headers.get("Origin") is None
            and request.headers.get("Sec-Fetch-Site") is None)


def _private_rejection(runtime, spec, request):
    """Reject a private call in the standard envelope and record it at a bounded rate."""
    request_id = str(uuid4())
    log = getattr(runtime, "runlog", None)
    event_id = None
    if not request.get(_PRIVATE_REJECTED):
        request[_PRIVATE_REJECTED] = True
        now = monotonic()
        key = f"{spec.method} {spec.path}"
        if log is not None and now - _private_rejections.get(key, float("-inf")) >= _PRIVATE_REJECTION_INTERVAL:
            _private_rejections[key] = now
            correlation = Correlation(log.runtime_id, initiator="agent" if is_agent(request) else "user",
                                      request_id=request_id)
            with context(log, correlation):
                event_id = record("http.request", "finished", outcome="denied", stage="authorize_private_route",
                                  reason_code="runtime_binding_rejected", error_code="UNAUTHORIZED_STORAGE_OPERATION",
                                  failure_role="primary", source="host.api",
                                  attrs={"method": spec.method, "route": spec.path, "http_status": 403})
    return storage_error_response(StorageError("UNAUTHORIZED_STORAGE_OPERATION"), request_id, event_id=event_id,
                                  evidence=FailureEvidence("authorize_private_route", "runtime_binding_rejected"))
