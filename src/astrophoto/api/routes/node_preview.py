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
from ...services.media.pixels import PixelFrame
from ...services.nodes.cache import CanvasCache
from ...services.nodes.preview.display import render_pixels
from ...services.nodes.preview.frames import MatrixFrame
from ...services.nodes.results import NodeResult, NodeResults, ResultInfo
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


def _lease(results: NodeResults, reference: NodeResultReference, leases: ExitStack) -> tuple[Path | MatrixFrame, ResultInfo]:
    ref = NodeResult(reference.canvas_id, reference.node_id, reference.generation, reference.port)
    path, _, info = leases.enter_context(results.observe_image(ref))
    return path, info


def _render(cache: CanvasCache, data: NodeRenderRequest) -> tuple[PixelFrame, dict[str, str]]:
    if not cache.available:
        raise AstroPhotoError(ApplicationErrorCode.CACHE_UNAVAILABLE)
    results = cache.results
    with ExitStack() as leases:
        baseline = None
        baseline_range = None
        # Snapshot metadata and pin both publications before releasing the cache lock.
        with results.lock:
            try:
                path, info = _lease(results, data.source, leases)
                if data.baseline is not None:
                    baseline, baseline_info = _lease(results, data.baseline, leases)
                    baseline_range = baseline_info.display_range
            except (FileNotFoundError, KeyError, RuntimeError) as exc:
                raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND) from exc
        original = path.shape[-2:] if isinstance(path, MatrixFrame) else None
        raw = None
        if data.viewport and len(data.viewport) == 4:
            x, y, width, height = data.viewport
            step = 1 << data.level
            if not original or (x + width - 1) * step >= original[1] or (y + height - 1) * step >= original[0]:
                raise AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
            if not data.level and width == height == 1 and isinstance(path, MatrixFrame):
                raw = ",".join(str(float(v)) for v in path.data.reshape(-1, *original)[:, y, x])
        frame, independent = render_pixels(
            path,
            level=data.level,
            viewport=data.viewport,
            mode=data.mode,
            linked=data.linked,
            baseline=baseline,
            display_range=info.display_range,
            baseline_range=baseline_range,
        )
    headers = {
        "X-AstroPhoto-Pixel-Format": "uint16le" if isinstance(path, Path) else "uint8",
        "X-AstroPhoto-Original-Width": str(original[1] if original else frame.width),
        "X-AstroPhoto-Original-Height": str(original[0] if original else frame.height),
        "X-AstroPhoto-Independent": "1" if independent else "0",
    }
    if raw is not None:
        headers["X-AstroPhoto-Sample"] = raw
    if info.placement is not None:
        headers["X-AstroPhoto-Placement"] = ",".join(map(str, info.placement))
    return frame, headers


async def render(request: web.Request, ctx: RequestContext, response: NativeResponse) -> web.Response:
    data = RequestData(
        dict(request.match_info), tuple(request.query.items()), await read_json_body(request, DEFAULT_JSON_LIMIT_BYTES)
    ).parse(path_model=None, query_model=None, body_model=NodeRenderRequest, required=True, agent=ctx.caller.agent)
    frame, headers = await run_blocking_work(
        partial(_render, require_services(ctx).cache, cast(NodeRenderRequest, data.body)), worker_event_source="http"
    )
    return pixel_response(frame, headers)


def _names(cache: CanvasCache, data: NodeResultReference) -> MemberNames:
    if not cache.available:
        raise AstroPhotoError(ApplicationErrorCode.CACHE_UNAVAILABLE)
    try:
        return MemberNames(names=cache.results.member_names(NodeResult(data.canvas_id, data.node_id, data.generation, data.port)))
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
            action=lambda ctx, data: _names(require_services(ctx).cache, cast(NodeResultReference, data.body)),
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
