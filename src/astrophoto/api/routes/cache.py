"""Read and reconcile the browser's open ComfyUI workflows."""

from typing import cast

from ...services.nodes.cache import CanvasCacheSnapshotRecord, CanvasDisplayNameRecord, CanvasResultCacheInventoryRecord, CanvasResultScope
from ..dependencies import RequestStorageScope, resolve_library_services
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..router import JsonHttpRouteDefinition


def build_cache_routes() -> list[JsonHttpRouteDefinition]:
    """Build HTTP route definitions for browser canvas cache operations."""
    return [
        JsonHttpRouteDefinition(
            http_method_name="GET",
            route_path_template="/cache",
            request_access_policy=RequestAccessPolicy.DIRECT,
            browser_target_kind=BrowserTargetKind.STORAGE,
            storage_request_scope=RequestStorageScope.STORAGE,
            maximum_body_byte_count=0,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).canvas_result_cache.read_cache_inventory(),
            response_output_model=CanvasResultCacheInventoryRecord,
        ),
        JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/cache/close",
            request_access_policy=RequestAccessPolicy.DIRECT,
            browser_target_kind=BrowserTargetKind.STORAGE,
            storage_request_scope=RequestStorageScope.STORAGE,
            body_input_model=CanvasDisplayNameRecord,
            is_body_required=True,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).canvas_result_cache.remove_canvas_cache(
                cast(
                    CanvasDisplayNameRecord,
                    validated_http_input.validated_body_input,
                ).canvas_display_name
            ),
            success_status_code=204,
            response_output_model=None,
        ),
        JsonHttpRouteDefinition(
            http_method_name="POST",
            route_path_template="/cache/sync",
            request_access_policy=RequestAccessPolicy.DIRECT,
            browser_target_kind=BrowserTargetKind.STORAGE,
            storage_request_scope=RequestStorageScope.STORAGE,
            body_input_model=CanvasCacheSnapshotRecord,
            is_body_required=True,
            route_action_callback=lambda http_request_context, validated_http_input: resolve_library_services(
                http_request_context
            ).canvas_result_cache.sync_canvas_cache(
                cast(
                    CanvasCacheSnapshotRecord,
                    validated_http_input.validated_body_input,
                )
            ),
            response_output_model=CanvasResultScope,
        ),
    ]
