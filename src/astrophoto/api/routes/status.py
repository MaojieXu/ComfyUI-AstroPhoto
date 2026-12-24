from collections.abc import Awaitable, Callable

from ...app import Application
from ...schemas.common import Empty
from ...schemas.status import ApplicationState, Capability, McpDetails, McpStatus, PreviewPreferences, Status, StorageStatus
from ..dependencies import RequestContext, Scope
from ..middleware.security import AccessPolicy, BrowserTarget
from ..request import JsonInput
from ..router import JsonRoute


def snapshot[T](app: Application[T], mcp: McpStatus, groups: tuple[str, ...] = ()) -> Status:
    """Publish one consistent preview revision alongside current storage health."""
    state, identity, reason = app.storage.read_library_storage_snapshot()
    storage = StorageStatus.model_validate(
        {
            "status": state,
            "instance_id": identity if state == "ready" else None,
            **({"reason_code": reason} if state == "unavailable" and reason == "storage_in_use" else {}),
        }
    )
    overall: ApplicationState
    if app.stopping:
        overall = "stopping"
    elif state == "opening":
        overall = "starting"
    elif state != "ready" or mcp.status == "failed":
        overall = "degraded"
    else:
        overall = "ready"
    available = state == "ready" and not app.stopping
    unavailable = "storage_in_use" if reason == "storage_in_use" else "storage_unavailable"
    capabilities = {
        key: Capability(available=True) if available else Capability(available=False, reason_code=unavailable) for key in groups
    }
    if available and "canvas_cache" in capabilities and not app.cache_available:
        capabilities["canvas_cache"] = Capability(available=False, reason_code="cache_unavailable")
    preview = None
    if app.environment:
        current = app.environment.runtime_settings_manager.current_saved_environment
        preview = PreviewPreferences(
            revision=current.revision,
            hover_enabled=current.preview.hover_enabled,
            node_auto_preview=current.preview.node_auto_preview,
            hover_delay_ms=current.preview.hover_delay_ms,
            max_edge=current.preview.max_edge,
        )
    return Status(preview=preview, status=overall, runtime_id=app.runtime.runtime_id, storage=storage, mcp=mcp, capabilities=capabilities)


def status_route[T](
    app: Application[T], summary: Callable[[], McpStatus] = lambda: McpStatus(status="stopped"), *, groups: tuple[str, ...] = ()
) -> JsonRoute:
    return JsonRoute(
        method="GET",
        path="/status",
        action=lambda ctx, call: snapshot(app, summary(), groups),
        policy=AccessPolicy.LOCAL,
        target=BrowserTarget.DISCOVERY,
        scope=Scope.RUNTIME,
        response_model=Status,
        body_limit=0,
        poll=True,
    )


def runtime_routes[T](app: Application[T], groups: tuple[str, ...] = ()) -> list[JsonRoute]:
    listener = app.listener
    if listener is None:
        return [status_route(app, groups=groups)]

    async def retry() -> Status:
        await listener.retry()
        return snapshot(app, listener.summary(), groups)

    return [status_route(app, listener.summary, groups=groups), *mcp_routes(listener.details, retry)]


def mcp_routes(details: Callable[[], McpDetails], retry: Callable[[], Awaitable[Status]]) -> tuple[JsonRoute, JsonRoute]:
    """Only register when a listener controller is supplied."""

    async def retry_listener(ctx: RequestContext, call: JsonInput) -> Status:
        return await retry()

    return (
        JsonRoute(
            method="GET",
            path="/mcp",
            action=lambda ctx, call: details(),
            policy=AccessPolicy.LOCAL,
            target=BrowserTarget.RUNTIME,
            scope=Scope.RUNTIME,
            response_model=McpDetails,
            body_limit=0,
        ),
        JsonRoute(
            method="POST",
            path="/mcp/retry",
            action=retry_listener,
            policy=AccessPolicy.MCP_RETRY,
            target=BrowserTarget.RUNTIME,
            scope=Scope.RUNTIME,
            response_model=Status,
            body_model=Empty,
            body_required=True,
        ),
    )
