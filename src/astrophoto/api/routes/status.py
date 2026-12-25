"""Expose application status, capabilities, and MCP listener HTTP routes."""

from collections.abc import Awaitable, Callable

from ...app import AstroPhotoApplication
from ...schemas.schema_models import Empty
from ...schemas.status import ApplicationState, Capability, McpDetails, McpStatus, PreviewPreferences, Status, StorageStatus
from ..dependencies import HttpRequestContext, RequestStorageScope
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..request import ValidatedHttpInput
from ..router import JsonHttpRouteDefinition


def build_application_status[T](
    bound_application_instance: AstroPhotoApplication[T],
    mcp_detail_status: McpStatus,
    capability_group_names: tuple[str, ...] = (),
) -> Status:
    """Publish preview preferences alongside current storage and MCP health.

    Args:
        bound_application_instance: Application whose storage and runtime state are observed.
        mcp_detail_status: Current safe MCP listener summary.
        capability_group_names: Complete route capability groups installed in this batch.

    Returns:
        Consistent public status model for the active application lifetime.
    """
    (
        storage_lifecycle_state,
        library_instance_identity,
        storage_unavailable_reason,
    ) = bound_application_instance.library_storage_manager.read_library_storage_snapshot()
    storage_status_payload = StorageStatus.model_validate(
        {
            "status": storage_lifecycle_state,
            "instance_id": (library_instance_identity if storage_lifecycle_state == "ready" else None),
            **(
                {"reason_code": storage_unavailable_reason}
                if storage_lifecycle_state == "unavailable" and storage_unavailable_reason == "storage_in_use"
                else {}
            ),
        }
    )
    application_status_state: ApplicationState
    if bound_application_instance.is_stopping_requests:
        application_status_state = "stopping"
    elif storage_lifecycle_state == "opening":
        application_status_state = "starting"
    elif storage_lifecycle_state != "ready" or mcp_detail_status.status == "failed":
        application_status_state = "degraded"
    else:
        application_status_state = "ready"
    is_storage_available = (
        storage_lifecycle_state == "ready"
        and not bound_application_instance.is_stopping_requests
    )
    unavailable_reason_code = "storage_in_use" if storage_unavailable_reason == "storage_in_use" else "storage_unavailable"
    capability_status_map = {
        capability_group_name: Capability(available=True)
        if is_storage_available
        else Capability(available=False, reason_code=unavailable_reason_code)
        for capability_group_name in capability_group_names
    }
    if (
        is_storage_available
        and "canvas_cache" in capability_status_map
        and not bound_application_instance.is_cache_available
    ):
        capability_status_map["canvas_cache"] = Capability(available=False, reason_code="cache_unavailable")
    preview_preferences_snapshot = None
    if bound_application_instance.environment_settings_service:
        current_saved_preferences = bound_application_instance.environment_settings_service.runtime_settings_manager.current_saved_environment
        preview_preferences_snapshot = PreviewPreferences(
            revision=current_saved_preferences.revision,
            hover_enabled=current_saved_preferences.preview.hover_enabled,
            node_auto_preview=current_saved_preferences.preview.node_auto_preview,
            hover_delay_ms=current_saved_preferences.preview.hover_delay_ms,
            max_edge=current_saved_preferences.preview.max_edge,
        )
    return Status(
        preview=preview_preferences_snapshot,
        status=application_status_state,
        runtime_id=bound_application_instance.application_runtime_context.application_runtime_identifier,
        storage=storage_status_payload,
        mcp=mcp_detail_status,
        capabilities=capability_status_map,
    )


def build_status_route[T](
    bound_application_instance: AstroPhotoApplication[T],
    mcp_status_summary_provider: Callable[[], McpStatus] = lambda: McpStatus(status="stopped"),
    *,
    capability_group_names: tuple[str, ...] = (),
) -> JsonHttpRouteDefinition:
    """Build the polled discovery route reporting application status.

    Args:
        bound_application_instance: Application whose status snapshot is exposed.
        mcp_status_summary_provider: Callable returning the latest safe MCP summary.
        capability_group_names: Complete route capability groups in this batch.

    Returns:
        Status route definition marked for background polling logs.
    """
    return JsonHttpRouteDefinition(
        http_method_name="GET",
        route_path_template="/status",
        route_action_callback=lambda _http_request_context, _validated_http_input: build_application_status(
            bound_application_instance,
            mcp_status_summary_provider(),
            capability_group_names,
        ),
        request_access_policy=RequestAccessPolicy.LOCAL,
        browser_target_kind=BrowserTargetKind.DISCOVERY,
        storage_request_scope=RequestStorageScope.RUNTIME,
        response_output_model=Status,
        maximum_body_byte_count=0,
        is_poll_request=True,
    )


def build_runtime_routes[T](
    bound_application_instance: AstroPhotoApplication[T],
    capability_group_names: tuple[str, ...] = (),
) -> list[JsonHttpRouteDefinition]:
    """Build status and optional MCP listener route definitions.

    Args:
        bound_application_instance: Application owning optional listener and status state.
        capability_group_names: Complete route capability groups in this batch.

    Returns:
        Runtime route definitions, including MCP routes when a listener exists.
    """
    mcp_listener_instance = bound_application_instance.mcp_listener_controller
    if mcp_listener_instance is None:
        return [
            build_status_route(
                bound_application_instance,
                capability_group_names=capability_group_names,
            )
        ]

    async def retry_mcp_listener() -> Status:
        """Retry the MCP listener and return the refreshed public status."""
        await mcp_listener_instance.retry_listener_startup()
        return build_application_status(
            bound_application_instance,
            mcp_listener_instance.read_listener_summary(),
            capability_group_names,
        )

    return [
        build_status_route(
            bound_application_instance,
            mcp_listener_instance.read_listener_summary,
            capability_group_names=capability_group_names,
        ),
        *build_mcp_routes(mcp_listener_instance.read_listener_details, retry_mcp_listener),
    ]


def build_mcp_routes(
    mcp_details_provider: Callable[[], McpDetails],
    retry_status_operation: Callable[[], Awaitable[Status]],
) -> tuple[JsonHttpRouteDefinition, JsonHttpRouteDefinition]:
    """Build MCP listener detail and retry routes when a listener is supplied.

    Args:
        mcp_details_provider: Callable returning the latest safe MCP details.
        retry_status_operation: Callable retrying listener startup and returning status.

    Returns:
        Registered MCP detail and retry route definitions.
    """

    async def retry_mcp_listener(
        http_request_context: HttpRequestContext,
        validated_http_input: ValidatedHttpInput,
    ) -> Status:
        """Retry the listener through the same-origin recovery endpoint.

        Args:
            http_request_context: Authorized runtime-scoped request context.
            validated_http_input: Validated empty JSON request body.

        Returns:
            Refreshed public status after the retry attempt.
        """
        return await retry_status_operation()

    return (
        JsonHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/mcp",
            route_action_callback=lambda _http_request_context, _validated_http_input: mcp_details_provider(),
            request_access_policy=RequestAccessPolicy.LOCAL,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.RUNTIME,
            response_output_model=McpDetails,
            maximum_body_byte_count=0,
        ),
        JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/mcp/retry",
            route_action_callback=retry_mcp_listener,
            request_access_policy=RequestAccessPolicy.MCP_RETRY,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.RUNTIME,
            response_output_model=Status,
            body_input_model=Empty,
            is_body_required=True,
        ),
    )
