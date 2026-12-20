"""Same-origin callbacks on the host loop, even when MCP workers are waiting."""

from typing import cast

from ...core.config.mcp import WORKFLOW_REPLY_LIMIT
from ...schemas.workflow import Browser, Reply
from ...services.workflow import WorkflowBridge
from ..dependencies import RequestContext, Scope
from ..middleware.security import AccessPolicy, BrowserTarget
from ..request import JsonInput
from ..router import JsonRoute


def workflow_routes(bridge: WorkflowBridge) -> list[JsonRoute]:
    async def register(ctx: RequestContext, request: JsonInput) -> None:
        bridge.register(cast(Browser, request.body).client_id)

    async def reply(ctx: RequestContext, request: JsonInput) -> None:
        bridge.reply(cast(Reply, request.body))

    return [
        JsonRoute(
            method="POST",
            path="/workflow/register",
            policy=AccessPolicy.SAME_ORIGIN,
            target=BrowserTarget.RUNTIME,
            scope=Scope.RUNTIME,
            action=register,
            body_model=Browser,
            body_required=True,
            status=204,
            response_model=None,
        ),
        JsonRoute(
            method="POST",
            path="/workflow/reply",
            policy=AccessPolicy.SAME_ORIGIN,
            target=BrowserTarget.RUNTIME,
            scope=Scope.RUNTIME,
            action=reply,
            body_model=Reply,
            body_required=True,
            status=204,
            response_model=None,
            body_limit=WORKFLOW_REPLY_LIMIT,
        ),
    ]
