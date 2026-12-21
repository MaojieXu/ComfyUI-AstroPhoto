"""Render a published node result without starting a node run."""

from contextlib import ExitStack
from functools import partial
from pathlib import Path
from typing import Literal, cast

from aiohttp import web

from ...core.concurrency import run_blocking
from ...core.config.http import DEFAULT_JSON_LIMIT
from ...core.error_catalog import ErrorCode
from ...core.errors import AstroPhotoError
from ...host.source_dialog import pick_source
from ...schemas.common import InputModel, OutputModel
from ...schemas.node_preview import NodeRenderRequest, NodeResultReference
from ...services.nodes.cache import CanvasCache
from ...services.nodes.preview.display import render_png
from ...services.environment import Environment
from ...services.nodes.results import NodeResult, NodeResults, ResultInfo
from ..dependencies import RequestContext, Scope, require_services
from ..middleware.security import AccessPolicy, BrowserTarget, CallerKind
from ..request import RequestData, read_json_body
from ..router import JsonRoute, NativeResponse, NativeRoute


class MemberNames(OutputModel):
    names: list[str]


class SourcePicker(InputModel):
    kind: Literal["file", "folder"]
    language: Literal["zh", "en"] = "en"


class SourcePicked(OutputModel):
    status: Literal["selected", "cancelled", "busy", "unavailable"]
    path: str | None


def _pick(data: SourcePicker) -> dict[str, str | None]:
    return pick_source(data.kind, "选择天文素材" if data.language == "zh" else "Select astrophotography source")


def _lease(results: NodeResults, reference: NodeResultReference, leases: ExitStack) -> tuple[Path, ResultInfo]:
    ref = NodeResult(reference.canvas_id, reference.node_id, reference.generation, reference.port)
    path, _, info = leases.enter_context(results.acquire_with_info(ref, formal=False))
    return path, info


def _render(cache: CanvasCache, data: NodeRenderRequest, edge: int | None = None) -> tuple[bytes, dict[str, str]]:
    if not cache.available:
        raise AstroPhotoError(ErrorCode.CACHE_UNAVAILABLE)
    results = cache.results
    display_edge = results.settings.preview_display_edge if edge is None else edge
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
                raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND) from exc
        png, width, height, independent = render_png(
            path,
            mode=data.mode,
            linked=data.linked,
            edge=0 if data.native else display_edge,
            baseline=baseline,
            display_range=info.display_range,
            baseline_range=baseline_range,
        )
    original_width, original_height = info.original_size or (width, height)
    headers = {
        "X-AstroPhoto-Width": str(width),
        "X-AstroPhoto-Height": str(height),
        "X-AstroPhoto-Original-Width": str(original_width),
        "X-AstroPhoto-Original-Height": str(original_height),
        "X-AstroPhoto-Independent": "1" if independent else "0",
    }
    if info.placement is not None:
        headers["X-AstroPhoto-Placement"] = ",".join(map(str, info.placement))
    return png, headers


async def render(
    request: web.Request, ctx: RequestContext, response: NativeResponse, *, environment: Environment | None = None
) -> web.Response:
    data = RequestData(dict(request.match_info), tuple(request.query.items()), await read_json_body(request, DEFAULT_JSON_LIMIT)).parse(
        path_model=None, query_model=None, body_model=NodeRenderRequest, required=True, agent=ctx.caller.agent
    )
    edge = environment.saved.values.max_edge if environment is not None else None
    png, headers = await run_blocking(
        partial(_render, require_services(ctx).cache, cast(NodeRenderRequest, data.body), edge), source="http"
    )
    return web.Response(body=png, content_type="image/png", headers=headers)


def _names(cache: CanvasCache, data: NodeResultReference) -> MemberNames:
    if not cache.available:
        raise AstroPhotoError(ErrorCode.CACHE_UNAVAILABLE)
    try:
        return MemberNames(names=cache.results.member_names(NodeResult(data.canvas_id, data.node_id, data.generation, data.port)))
    except (KeyError, RuntimeError) as exc:
        raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND) from exc


def routes(environment: Environment | None = None) -> list[NativeRoute | JsonRoute]:
    return [
        NativeRoute(
            method="POST",
            path="/nodes/render",
            action=partial(render, environment=environment),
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
