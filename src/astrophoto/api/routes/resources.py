"""Local runtime-only resource observations and manual release requests."""

from functools import partial

from ...schemas.resources import (
    ResourceDetailsPage,
    ResourceDetailsQueryModel,
    ResourceReleaseReceipt,
    ResourceTraceInput,
    ResourceTraceStatus,
    ResourceUsageSnapshot,
)
from ...schemas.schema_models import EmptyInputModel
from ...services.resources.manager import RuntimeResourceManager
from ..dependencies import RequestStorageScope
from ..middleware.security import BrowserTargetKind, CallerAccessKind, RequestAccessPolicy
from ..router import JsonHttpRouteDefinition


def build_resource_routes(runtime_resource_manager: RuntimeResourceManager) -> list[JsonHttpRouteDefinition]:
    """Keep release operations independent of storage availability and reject arbitrary parameters.

    Args:
        runtime_resource_manager: Single admission controller for the addressed application.
    """
    runtime_resource_route=partial(JsonHttpRouteDefinition,request_access_policy=RequestAccessPolicy.LIBRARY,
                                   browser_target_kind=BrowserTargetKind.RUNTIME,caller_access_kind=CallerAccessKind.BROWSER,
                                   storage_request_scope=RequestStorageScope.RUNTIME)
    return [
        runtime_resource_route(
            http_method_name="GET",route_path_template="/resources/details",maximum_body_byte_count=0,
            query_input_model=ResourceDetailsQueryModel,response_output_model=ResourceDetailsPage,is_poll_request=True,
            route_action_callback=lambda _http_request_context,validated_http_input:
                runtime_resource_manager.runtime_resource_registry.read_resource_details(validated_http_input.validated_query_input),
        ),
        runtime_resource_route(
            http_method_name="POST",route_path_template="/resources/trace",body_input_model=ResourceTraceInput,
            is_body_required=True,response_output_model=ResourceTraceStatus,
            route_action_callback=lambda _http_request_context,validated_http_input:
                runtime_resource_manager.runtime_resource_registry.set_resource_tracing(validated_http_input.validated_body_input.is_tracing_enabled),
        ),
        runtime_resource_route(
            http_method_name="GET",route_path_template="/resources/status",maximum_body_byte_count=0,
            response_output_model=ResourceUsageSnapshot,is_poll_request=True,
            route_action_callback=lambda _http_request_context,_validated_http_input:runtime_resource_manager.read_resource_status(),
        ),
        runtime_resource_route(
            http_method_name="POST",route_path_template="/resources/release-idle",body_input_model=EmptyInputModel,
            is_body_required=True,response_output_model=ResourceReleaseReceipt,
            route_action_callback=lambda _http_request_context,_validated_http_input:runtime_resource_manager.release_idle_resources(),
        ),
    ]
