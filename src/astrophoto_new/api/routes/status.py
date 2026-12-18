from collections.abc import Awaitable, Callable

from ...app import Application
from ...schemas.common import Empty
from ...schemas.status import McpDetails, McpStatus, Status, StorageStatus
from ..dependencies import Scope
from ..middleware.security import AccessPolicy, BrowserTarget
from ..router import JsonRoute


def snapshot(app: Application, mcp: McpStatus) -> Status:
    state, identity, reason = app.storage.snapshot()
    storage = StorageStatus.model_validate(
        {
            "status": state,
            "instance_id": identity if state == "ready" else None,
            **({"reason_code": reason} if state == "unavailable" and reason == "storage_in_use" else {}),
        }
    )
    if app.stopping:
        overall = "stopping"
    elif state == "opening":
        overall = "starting"
    elif state != "ready" or mcp.status == "failed":
        overall = "degraded"
    else:
        overall = "ready"
    return Status(status=overall, runtime_id=app.runtime.runtime_id, storage=storage, mcp=mcp, capabilities={})


def status_route(app: Application, summary: Callable[[], McpStatus] = lambda: McpStatus(status="stopped")) -> JsonRoute:
    return JsonRoute(
        method="GET",
        path="/status",
        action=lambda ctx, call: snapshot(app, summary()),
        policy=AccessPolicy.LOCAL,
        target=BrowserTarget.DISCOVERY,
        scope=Scope.RUNTIME,
        response_model=Status,
        body_limit=0,
        poll=True,
    )


def runtime_routes(app: Application) -> list[JsonRoute]:
    listener = app.listener
    if listener is None:
        return [status_route(app)]

    async def retry() -> Status:
        await listener.retry()
        return snapshot(app, listener.summary())

    return [status_route(app, listener.summary), *mcp_routes(listener.details, retry)]


def mcp_routes(details: Callable[[], McpDetails], retry: Callable[[], Awaitable[Status]]) -> tuple[JsonRoute, JsonRoute]:
    """Only register when a listener controller is supplied."""

    async def retry_listener(ctx, call) -> Status:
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
