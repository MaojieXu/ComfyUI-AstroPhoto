"""Expose application status, capabilities, and MCP listener HTTP routes."""

from collections.abc import Awaitable, Callable

from ...app import AstroPhotoApplication
from ...schemas.schema_models import EmptyInputModel
from ...schemas.status import (
    ApplicationLifecycleState,
    LibraryStorageStatus,
    McpListenerDetailsResponse,
    McpListenerStatus,
    RuntimeCapabilityStatus,
    RuntimePreviewDisplayPreferences,
    RuntimeStatusResponse,
)
from ..dependencies import HttpRequestContext, RequestStorageScope
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..request import ValidatedHttpInput
from ..router import JsonHttpRouteDefinition


def build_application_status[T](
    bound_application_instance: AstroPhotoApplication[T],
    mcp_detail_status: McpListenerStatus,
    capability_group_names: tuple[str, ...] = (),
) -> RuntimeStatusResponse:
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
    storage_status_payload = LibraryStorageStatus.model_validate(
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
    application_status_state: ApplicationLifecycleState
    if bound_application_instance.is_stopping_requests:
        application_status_state = "stopping"
    elif storage_lifecycle_state == "opening":
        application_status_state = "starting"
    elif storage_lifecycle_state != "ready" or mcp_detail_status.listener_lifecycle_status == "failed":
        application_status_state = "degraded"
    else:
        application_status_state = "ready"
    is_capability_base_available = (
        storage_lifecycle_state == "ready"
        and not bound_application_instance.is_stopping_requests
    )
    unavailable_reason_code = "storage_in_use" if storage_unavailable_reason == "storage_in_use" else "storage_unavailable"
    capability_status_map = {
        capability_group_name: RuntimeCapabilityStatus(is_capability_available=True)
        if is_capability_base_available
        else RuntimeCapabilityStatus(
            is_capability_available=False,
            capability_reason_code=unavailable_reason_code,
        )
        for capability_group_name in capability_group_names
    }
    if (
        is_capability_base_available
        and "canvas_cache" in capability_status_map
        and not bound_application_instance.is_cache_available
    ):
        capability_status_map["canvas_cache"] = RuntimeCapabilityStatus(
            is_capability_available=False,
            capability_reason_code="cache_unavailable",
        )
    preview_preferences_snapshot = None
    if bound_application_instance.environment_settings_service:
        current_saved_preferences = bound_application_instance.environment_settings_service.runtime_settings_manager.current_saved_environment
        preview_preferences_snapshot = RuntimePreviewDisplayPreferences(
            preference_document_revision=current_saved_preferences.preference_document_revision,
            is_hover_preview_enabled=current_saved_preferences.runtime_preview_preferences.is_hover_preview_enabled,
            is_node_auto_preview_enabled=current_saved_preferences.runtime_preview_preferences.is_node_auto_preview_enabled,
            hover_delay_ms=current_saved_preferences.runtime_preview_preferences.hover_delay_ms,
            preview_edge_limit_pixels=current_saved_preferences.runtime_preview_preferences.preview_edge_limit_pixels,
        )
    return RuntimeStatusResponse(
        preview_display_preferences=preview_preferences_snapshot,
        application_lifecycle_state=application_status_state,
        application_runtime_identifier=bound_application_instance.application_runtime_context.application_runtime_identifier,
        library_storage_status=storage_status_payload,
        mcp_listener_status=mcp_detail_status,
        runtime_capabilities_by_name=capability_status_map,
    )


def build_status_route[T](
    bound_application_instance: AstroPhotoApplication[T],
    mcp_status_summary_provider: Callable[[], McpListenerStatus] = lambda: McpListenerStatus(status="stopped"),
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
        response_output_model=RuntimeStatusResponse,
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

    async def retry_mcp_listener() -> RuntimeStatusResponse:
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
    mcp_details_provider: Callable[[], McpListenerDetailsResponse],
    retry_status_operation: Callable[[], Awaitable[RuntimeStatusResponse]],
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
    ) -> RuntimeStatusResponse:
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
            response_output_model=McpListenerDetailsResponse,
            maximum_body_byte_count=0,
        ),
        JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/mcp/retry",
            route_action_callback=retry_mcp_listener,
            request_access_policy=RequestAccessPolicy.MCP_RETRY,
            browser_target_kind=BrowserTargetKind.RUNTIME,
            storage_request_scope=RequestStorageScope.RUNTIME,
            response_output_model=RuntimeStatusResponse,
            body_input_model=EmptyInputModel,
            is_body_required=True,
        ),
    )
