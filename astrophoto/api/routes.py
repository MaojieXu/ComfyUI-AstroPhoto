"""Route registration on ComfyUI's own RouteTableDef."""

from functools import partial
from typing import TYPE_CHECKING

from .canvas import canvas_routes
from .contract import RouteSpec
from .dispatch import handler
from .scientific import scientific_routes
from .status import status_handler
from .storage import BASE, storage_routes

if TYPE_CHECKING:
    from ..bootstrap import Runtime

STATUS_PATH = f"{BASE}/status"


def native_routes(definitions, group, auth="storage"):
    return [RouteSpec(*definition, group=group, auth=auth, typed=False) for definition in definitions]


def route_specs(runtime):
    from ..assets.catalog.routes import routes as catalog_routes
    from ..assets.direct_imports.routes import routes as direct_routes
    from ..assets.imports.routes import routes as import_routes
    from ..assets.library.routes import routes as library_routes
    from ..assets.projects.routes import routes as project_routes
    from ..equipment.devices.routes import routes as device_routes
    from ..equipment.trains.routes import routes as train_routes

    specs = [RouteSpec("GET", "/status", status_handler, group="status", auth="status", typed=False)]
    specs.extend(native_routes(storage_routes(), "storage"))
    specs.extend(import_routes())
    specs.extend(native_routes(scientific_routes(), "scientific"))
    if runtime.processing_bundle is not None:
        specs.extend(native_routes(runtime.processing_bundle.routes(), "siril"))
    specs.extend(device_routes())
    specs.extend(train_routes())
    specs.extend(direct_routes())
    specs.extend(library_routes())
    # These literal project paths overlap the catalog's /{resource} routes.
    specs.extend(project_routes())
    specs.extend(catalog_routes())
    specs.extend(native_routes(canvas_routes(runtime), "canvas", auth="canvas"))
    return specs


def register_routes(routes, runtime: "Runtime") -> "Runtime":
    existing = {(route.method, route.path): route.handler for route in routes if hasattr(route, "method")}
    key = ("GET", STATUS_PATH)
    if key in existing:
        previous = getattr(existing[key], "astrophoto_runtime", None)
        if previous is None:
            raise RuntimeError(f"Another handler already owns {STATUS_PATH}")
        previous.node_registered = runtime.node_registered
        return previous
    specs = route_specs(runtime)
    owned = set(existing)
    for spec in specs:
        key = (spec.method, BASE + spec.path)
        if key in owned:
            raise RuntimeError(f"Another handler already owns {key[1]}")
        owned.add(key)
    for spec in specs:
        path = BASE + spec.path
        if spec.group == "status":
            action = partial(spec.action, runtime=runtime)
            action.astrophoto_runtime = runtime
            action.astrophoto_route = spec
            routes.get(path)(action)
        else:
            action = spec.action if spec.group == "canvas" else handler(runtime, spec)
            action.astrophoto_route = spec
            routes.route(spec.method, path)(action)
    runtime.routes_registered = True
    return runtime
