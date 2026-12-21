"""Read and reconcile the browser's open ComfyUI workflows."""

from typing import cast

from ...services.nodes.cache import CacheInventory, CanvasName, CanvasScope, CanvasSnapshot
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
            action=lambda ctx, data: require_services(ctx).cache.read(),
            response_model=CacheInventory,
        ),
        JsonRoute(
            method="POST",
            path="/cache/close",
            policy=AccessPolicy.DIRECT,
            target=BrowserTarget.STORAGE,
            body_model=CanvasName,
            body_required=True,
            action=lambda ctx, data: require_services(ctx).cache.discard(cast(CanvasName, data.body).canvas),
            status=204,
            response_model=None,
        ),
        JsonRoute(
            method="POST",
            path="/cache/sync",
            policy=AccessPolicy.DIRECT,
            target=BrowserTarget.STORAGE,
            body_model=CanvasSnapshot,
            body_required=True,
            action=lambda ctx, data: require_services(ctx).cache.sync(cast(CanvasSnapshot, data.body)),
            response_model=CanvasScope,
        ),
    ]
