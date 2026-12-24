"""Read and reconcile the browser's open ComfyUI workflows."""

from typing import cast

from ...services.nodes.cache import CanvasCacheSnapshotRecord, CanvasDisplayNameRecord, CanvasResultCacheInventoryRecord, CanvasResultScope
from ..dependencies import require_services
from ..middleware.security import AccessPolicy, BrowserTarget
from ..router import JsonRoute


def routes() -> list[JsonRoute]:
    return [
        JsonRoute(
            method="GET",
            path="/cache",
            policy=AccessPolicy.DIRECT,
            target=BrowserTarget.STORAGE,
            body_limit=0,
            action=lambda ctx, data: require_services(ctx).canvas_result_cache.read_cache_inventory(),
            response_model=CanvasResultCacheInventoryRecord,
        ),
        JsonRoute(
            method="POST",
            path="/cache/close",
            policy=AccessPolicy.DIRECT,
            target=BrowserTarget.STORAGE,
            body_model=CanvasDisplayNameRecord,
            body_required=True,
            action=lambda ctx, data: require_services(ctx).canvas_result_cache.remove_canvas_cache(
                cast(CanvasDisplayNameRecord, data.body).canvas_display_name
            ),
            status=204,
            response_model=None,
        ),
        JsonRoute(
            method="POST",
            path="/cache/sync",
            policy=AccessPolicy.DIRECT,
            target=BrowserTarget.STORAGE,
            body_model=CanvasCacheSnapshotRecord,
            body_required=True,
            action=lambda ctx, data: require_services(ctx).canvas_result_cache.sync_canvas_cache(
                cast(CanvasCacheSnapshotRecord, data.body)
            ),
            response_model=CanvasResultScope,
        ),
    ]
