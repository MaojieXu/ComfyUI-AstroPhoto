"""Read and reconcile the browser's open ComfyUI workflows."""

from functools import partial
from typing import cast

from ...schemas.storage_actions import CacheInventoryQueryModel, CacheUsageResponse
from ...services.nodes.cache import CanvasCacheSnapshotRecord, CanvasDisplayNameRecord, CanvasResultCacheInventoryRecord, CanvasResultScope
from ...services.nodes.maintenance import inspect_cache_usage
from ...services.nodes.resources import sync_canvas_sources
from ..dependencies import HttpRequestContext, RequestStorageScope, resolve_library_services
from ..middleware.security import BrowserTargetKind, RequestAccessPolicy
from ..router import JsonHttpRouteDefinition


def _sync_canvas_snapshot(http_request_context: HttpRequestContext, canvas_cache_snapshot: CanvasCacheSnapshotRecord) -> CanvasResultScope:
    """Bind the graph snapshot to the authenticated library.

    Args:
        http_request_context: Current storage request.
        canvas_cache_snapshot: Validated canvas and selected sources.
    """
    active_library_services = resolve_library_services(http_request_context)
    return sync_canvas_sources(
        active_library_services.canvas_result_cache, active_library_services.library_media_runtime, canvas_cache_snapshot,
    )


def _read_cache_inventory(http_request_context,validated_http_input):
    """Query node bytes and leases only when requested by storage settings.

    Args:
        http_request_context: Bound library.
        validated_http_input: Optional usage flag.
    """
    active_library_services = resolve_library_services(http_request_context)
    if validated_http_input.validated_query_input.should_include_usage:
        return inspect_cache_usage(active_library_services.canvas_result_cache,active_library_services.asset_record_service.asset_token_manager)
    return active_library_services.canvas_result_cache.read_cache_inventory()


def build_cache_routes() -> list[JsonHttpRouteDefinition]:
    """Build HTTP route definitions for browser canvas cache operations."""
    canvas_cache_route = partial(
        JsonHttpRouteDefinition,
        request_access_policy=RequestAccessPolicy.DIRECT,
        browser_target_kind=BrowserTargetKind.STORAGE,
        storage_request_scope=RequestStorageScope.STORAGE,
    )
    return [
        canvas_cache_route(
            http_method_name="GET",
            route_path_template="/cache",
            maximum_body_byte_count=0,
            query_input_model=CacheInventoryQueryModel,
            route_action_callback=_read_cache_inventory,
            response_output_model=CanvasResultCacheInventoryRecord | CacheUsageResponse,
        ),
        canvas_cache_route(
            http_method_name="POST",
            route_path_template="/cache/close",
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
        canvas_cache_route(
            http_method_name="POST",
            route_path_template="/cache/sync",
            body_input_model=CanvasCacheSnapshotRecord,
            is_body_required=True,
            route_action_callback=lambda http_request_context, validated_http_input: _sync_canvas_snapshot(
                http_request_context,
                cast(
                    CanvasCacheSnapshotRecord,
                    validated_http_input.validated_body_input,
                )
            ),
            response_output_model=CanvasResultScope,
        ),
    ]
