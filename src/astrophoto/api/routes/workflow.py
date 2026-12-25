"""Same-origin callbacks on the host loop, even when MCP workers are waiting."""

from typing import cast

from ...schemas.workflow import WorkflowBrowserClient, WorkflowReplyDocument
from ...services.workflow import WorkflowClientRouterService
from ..dependencies import HttpRequestContext, RequestStorageScope
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..request import ValidatedHttpInput
from ..router import JsonHttpRouteDefinition

WORKFLOW_REPLY_LIMIT_BYTES = 8 * 1024**2


def build_workflow_routes(
    workflow_client_bridge: WorkflowClientRouterService,
) -> list[JsonHttpRouteDefinition]:
    """Build same-origin HTTP routes for browser workflow callbacks.

    Args:
        workflow_client_bridge: Service owning browser workflow clients and replies.

    Returns:
        Complete same-origin workflow callback route batch.
    """

    async def register_workflow_client(
        http_request_context: HttpRequestContext,
        validated_http_input: ValidatedHttpInput,
    ) -> None:
        """Register one browser workflow client on the host loop."""
        workflow_client_bridge.register_workflow_client(
            cast(
                WorkflowBrowserClient,
                validated_http_input.validated_body_input,
            ).browser_client_identifier
        )

    async def receive_workflow_reply(
        http_request_context: HttpRequestContext,
        validated_http_input: ValidatedHttpInput,
    ) -> None:
        """Deliver one browser workflow reply to the owning service."""
        workflow_client_bridge.receive_workflow_reply(cast(WorkflowReplyDocument, validated_http_input.validated_body_input))

    return [
        JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/workflow/register",
            request_access_policy=RequestAccessPolicy.SAME_ORIGIN,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.RUNTIME,
            route_action_callback=register_workflow_client,
            body_input_model=WorkflowBrowserClient,
            is_body_required=True,
            success_status_code=204,
            response_output_model=None,
        ),
        JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/workflow/reply",
            request_access_policy=RequestAccessPolicy.SAME_ORIGIN,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.RUNTIME,
            route_action_callback=receive_workflow_reply,
            body_input_model=WorkflowReplyDocument,
            is_body_required=True,
            success_status_code=204,
            response_output_model=None,
            maximum_body_byte_count=WORKFLOW_REPLY_LIMIT_BYTES,
        ),
    ]
