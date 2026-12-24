"""HTTP and MCP declarations for the isolated test extension only."""

from tests.support.probe import Probe, ProbeUpdate, Record

from astrophoto.api.dependencies import RequestContext, Scope
from astrophoto.api.middleware.security import AccessPolicy, BrowserTarget
from astrophoto.api.request import JsonInput
from astrophoto.api.router import JsonRoute
from astrophoto.app import Application
from astrophoto.core.constants import DEFAULT_JSON_LIMIT_BYTES
from astrophoto.mcp.discovery import Catalog, Operation
from astrophoto.schemas.common import Empty


def _get(ctx: RequestContext, call: JsonInput) -> Record:
    assert ctx.storage and isinstance(ctx.storage.active_library_services, Probe)
    return ctx.storage.active_library_services.get()


def _set(ctx: RequestContext, call: JsonInput) -> Record:
    assert ctx.storage and isinstance(ctx.storage.active_library_services, Probe)
    assert isinstance(call.body, ProbeUpdate)
    return ctx.storage.active_library_services.set(call.body.value, call.body.expected_version)


def probe_routes() -> list[JsonRoute]:
    return [
        JsonRoute(
            method=method,
            path="/test/probe",
            action=action,
            policy=AccessPolicy.LOCAL,
            scope=Scope.STORAGE,
            target=BrowserTarget.STORAGE,
            response_model=Record,
            body_model=model,
            body_required=model is not None,
            body_limit=0 if model is None else DEFAULT_JSON_LIMIT_BYTES,
        )
        for method, action, model in (("GET", _get, None), ("PATCH", _set, ProbeUpdate))
    ]


def operations(app: Application[Probe], rights: dict[str, bool]):
    def read(_: Empty):
        with app.storage.acquire_library_service_binding() as binding:
            return binding.active_library_services.get()

    def write(change: ProbeUpdate):
        with app.storage.acquire_library_service_binding() as binding:
            return binding.active_library_services.set(change.value, change.expected_version)

    return (
        Operation(
            name="probe_get",
            category="probe",
            description="Read the record.",
            parameters=Empty,
            output=Record,
            execute=read,
            read_only=True,
            visible=lambda: True,
            allowed=lambda: True,
        ),
        Operation(
            name="probe_set",
            category="probe",
            description="Update the record.",
            parameters=ProbeUpdate,
            output=Record,
            execute=write,
            read_only=False,
            visible=lambda: rights["visible"],
            allowed=lambda: rights["write"],
        ),
    )


def probe_catalog(app: Application[Probe]) -> Catalog:
    return Catalog({"probe": "Test record"}, operations(app, {"visible": True, "write": True}))
