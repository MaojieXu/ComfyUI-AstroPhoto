"""Render a published node result without starting a node run."""

from contextlib import ExitStack
from functools import partial
from pathlib import Path
from typing import Literal, cast

from aiohttp import web

from ...core.concurrency import run_blocking_work
from ...core.constants import DEFAULT_JSON_LIMIT_BYTES
from ...core.errors.catalog import ApplicationErrorCode
from ...core.errors.exceptions import AstroPhotoError
from ...core.i18n import translate_public_message
from ...host.source_dialog import pick_source
from ...schemas.common import InputModel, OutputModel
from ...schemas.node_preview import NodeRenderRequest, NodeResultReference
from ...services.media.pixels import PixelFrameBuffer
from ...services.nodes.cache import CanvasResultCache
from ...services.nodes.preview.display import render_preview_pixels
from ...services.nodes.preview.frames import PublishedMatrixFrameRecord
from ...services.nodes.results import NodeResultStore, PublishedNodeReference, PublishedResultMetadata
from ..dependencies import RequestContext, Scope, require_services
from ..middleware.security import AccessPolicy, BrowserTarget, CallerKind
from ..pixels import pixel_response
from ..request import RequestData, read_json_body
from ..router import JsonRoute, NativeResponse, NativeRoute


class MemberNames(OutputModel):
    names: list[str]


class SourcePicker(InputModel):
    kind: Literal["file", "folder", "program"]
    language: Literal["zh", "en"] = "en"


class SourcePicked(OutputModel):
    status: Literal["selected", "cancelled", "busy", "unavailable"]
    path: str | None


def _pick(data: SourcePicker) -> dict[str, str | None]:
    """Open the host picker with a localized title for the requested source kind."""
    if data.kind == "program":
        return pick_source("file", translate_public_message("dialogs.select_program", data.language))
    return pick_source(data.kind, translate_public_message("dialogs.select_source", data.language))


def _lease(
    results: NodeResultStore, reference: NodeResultReference, leases: ExitStack
) -> tuple[Path | PublishedMatrixFrameRecord, PublishedResultMetadata]:
    ref = PublishedNodeReference(reference.canvas_id, reference.node_id, reference.generation, reference.port)
    path, _, info = leases.enter_context(results.acquire_published_image(ref))
    return path, info


def _render(cache: CanvasResultCache, data: NodeRenderRequest) -> tuple[PixelFrameBuffer, dict[str, str]]:
    if not cache.is_cache_available:
        raise AstroPhotoError(ApplicationErrorCode.CACHE_UNAVAILABLE)
    results = cache.node_result_store
    with ExitStack() as leases:
        baseline = None
        baseline_range = None
        # Snapshot metadata and pin both publications before releasing the cache lock.
        with results.state_condition_lock:
            try:
                path, info = _lease(results, data.source, leases)
                if data.baseline is not None:
                    baseline, baseline_info = _lease(results, data.baseline, leases)
                    baseline_range = baseline_info.display_value_bounds
            except (FileNotFoundError, KeyError, RuntimeError) as exc:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND) from exc
        original = path.matrix_pixel_shape[-2:] if isinstance(path, PublishedMatrixFrameRecord) else None
        raw = None
        if data.viewport and len(data.viewport) == 4:
            x, y, width, height = data.viewport
            step = 1 << data.level
            if not original or (x + width - 1) * step >= original[1] or (y + height - 1) * step >= original[0]:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            if not data.level and width == height == 1 and isinstance(path, PublishedMatrixFrameRecord):
                raw = ",".join(str(float(v)) for v in path.published_matrix_pixels.reshape(-1, *original)[:, y, x])
        frame, independent = render_preview_pixels(
            path,
            pyramid_level_index=data.level,
            viewport_pixel_bounds=data.viewport,
            requested_stretch_mode=data.mode,
            is_channel_linked=data.linked,
            baseline_source_path=baseline,
            display_value_bounds=info.display_value_bounds,
            baseline_value_bounds=baseline_range,
        )
    headers = {
        "X-AstroPhoto-Pixel-Format": "uint16le" if isinstance(path, Path) else "uint8",
        "X-AstroPhoto-Original-Width": str(original[1] if original else frame.image_width_pixels),
        "X-AstroPhoto-Original-Height": str(original[0] if original else frame.image_height_pixels),
        "X-AstroPhoto-Independent": "1" if independent else "0",
    }
    if raw is not None:
        headers["X-AstroPhoto-Sample"] = raw
    if info.output_placement_rect is not None:
        headers["X-AstroPhoto-Placement"] = ",".join(map(str, info.output_placement_rect))
    return frame, headers


async def render(request: web.Request, ctx: RequestContext, response: NativeResponse) -> web.Response:
    data = RequestData(
        dict(request.match_info), tuple(request.query.items()), await read_json_body(request, DEFAULT_JSON_LIMIT_BYTES)
    ).parse(path_model=None, query_model=None, body_model=NodeRenderRequest, required=True, agent=ctx.caller.agent)
    frame, headers = await run_blocking_work(
        partial(_render, require_services(ctx).canvas_result_cache, cast(NodeRenderRequest, data.body)), worker_event_source="http"
    )
    return pixel_response(frame, headers)


def _names(cache: CanvasResultCache, data: NodeResultReference) -> MemberNames:
    if not cache.is_cache_available:
        raise AstroPhotoError(ApplicationErrorCode.CACHE_UNAVAILABLE)
    try:
        return MemberNames(
            names=cache.node_result_store.list_member_filenames(
                PublishedNodeReference(data.canvas_id, data.node_id, data.generation, data.port)
            )
        )
    except (KeyError, RuntimeError) as exc:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND) from exc


def routes() -> list[NativeRoute | JsonRoute]:
    return [
        NativeRoute(
            method="POST",
            path="/nodes/render",
            action=render,
            policy=AccessPolicy.LIBRARY,
            target=BrowserTarget.STORAGE,
            scope=Scope.STORAGE,
        ),
        JsonRoute(
            method="POST",
            path="/nodes/members",
            body_model=NodeResultReference,
            body_required=True,
            policy=AccessPolicy.LIBRARY,
            target=BrowserTarget.STORAGE,
            response_model=MemberNames,
            caller=CallerKind.BROWSER,
            action=lambda ctx, data: _names(require_services(ctx).canvas_result_cache, cast(NodeResultReference, data.body)),
        ),
        JsonRoute(
            method="POST",
            path="/nodes/pick-source",
            body_model=SourcePicker,
            body_required=True,
            policy=AccessPolicy.LIBRARY,
            target=BrowserTarget.STORAGE,
            response_model=SourcePicked,
            caller=CallerKind.BROWSER,
            action=lambda _ctx, data: _pick(cast(SourcePicker, data.body)),
        ),
    ]
