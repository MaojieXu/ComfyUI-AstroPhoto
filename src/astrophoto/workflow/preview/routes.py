"""Public contracts for workflow previews and result retirement."""

import asyncio
from base64 import b64encode
from dataclasses import asdict
from functools import partial
from typing import Annotated, Literal

from aiohttp import web
from pydantic import Field, StrictBool, field_validator

from ...api.contract import CanonicalId, Empty, InputModel, OutputModel, RouteSpec
from ...assets.fits import inspect_fits
from ...core.errors import FailureEvidence, StorageError
from ..execution.inputs import resolve_file
from ...storage.node_results import tab_node_scope
from ..registry import Registration
from .service import Link, Node, PreviewService
from . import file_chain, settings
from .display import DisplayRequest, render_source
from .schemas import PreviewSettings, ResultOwner, UpdatePreviewSettings


class NodeWidget(OutputModel):
    node_type: str
    mode: Literal["input", "output", "both"]
    port: str
    rectangle: str | None
    point: str | None
    output_port: str | None = None


class InspectorBinding(OutputModel):
    analysis: list[str]
    parameters: list[str]


class FileNodeWidget(OutputModel):
    node_type: str
    mode: Literal["files"]
    origin: Literal["source", "inputs", "result"]
    port: str | None
    source_slot: int | None
    result_key: str | None
    cached: bool
    inspector: InspectorBinding | None


class DeclaredWidget(OutputModel):
    node_type: str
    mode: Literal["declared"]
    definition: dict
    zh: dict


class NodeWidgets(OutputModel):
    nodes: list[Annotated[NodeWidget | FileNodeWidget | DeclaredWidget, Field(discriminator="mode")]]


class FitsPreviewInput(InputModel):
    image_path: Annotated[str, Field(min_length=1, max_length=32767)]
    display_factor: Literal[1, 2, 4, 8, 16] | None = None
    display_linked: StrictBool = True
    display_auto_stretch: StrictBool = True
    display_stretch_mode: Literal["none", "normal", "strong"] | None = None
    cache_node: file_chain.CacheNode | None = None

    @field_validator("display_factor", mode="before")
    @classmethod
    def _strict_display_factor(cls, value):
        if value is not None and type(value) is not int:
            raise ValueError("Display factor must be an integer")
        return value


def get_node_widgets(_lifecycle, _call, *, previews):
    nodes = []
    for node_id, declaration in previews.items():
        if isinstance(declaration, Registration):
            nodes.append(DeclaredWidget(node_type=node_id, mode="declared", definition=declaration.describe(),
                                        zh=declaration.describe("zh-CN")))
            continue
        preview = declaration.preview
        if preview.mode == "files":
            slot = None
            if preview.origin == "source":
                slot = next(index for index, port in enumerate(declaration.outputs) if port.id == preview.port)
            inspector = preview.inspector
            nodes.append(FileNodeWidget(
                node_type=node_id, mode="files", origin=preview.origin, port=preview.port,
                source_slot=slot, result_key=preview.result_key,
                cached=preview.cache_input is not None,
                inspector=InspectorBinding(analysis=list(inspector.analysis),
                                           parameters=list(inspector.parameters)) if inspector else None,
            ))
        else:
            nodes.append(NodeWidget(
                node_type=node_id, mode=preview.mode, port=preview.port, rectangle=preview.rectangle,
                point=preview.point, output_port=preview.output_port,
            ))
    return {"nodes": nodes}


def _png_response(preview):
    # The widget consumes the PNG body directly; dimensions travel in headers.
    return web.Response(body=preview["png"], content_type="image/png", headers={
        "Cache-Control": "no-store",
        "X-Preview-Bitpix": str(preview["bitpix"]),
        "X-Preview-Width": str(preview["width"]),
        "X-Preview-Height": str(preview["height"]),
        "X-Preview-Channels": str(preview["channels"]),
    })


def display_fits_preview(storage, call, *, previews=None):
    body = call.body
    request = DisplayRequest(
        mode=body.display_stretch_mode or ("normal" if body.display_auto_stretch else "none"),
        factor=body.display_factor,
        linked=body.display_linked,
    )
    if body.cache_node is not None:
        node_type = body.cache_node.node_type
        declaration = (previews or {}).get(node_type)
        if isinstance(declaration, Registration):
            port = next((field.id for field in declaration.node.inputs if field.type == "ASTRO_FILE_SOURCE"), None)
        else:
            preview = declaration.preview if declaration else None
            port = preview.cache_input if preview else None
            if port is None and preview and preview.mode == "input":
                port = preview.port
        if port is None:
            raise StorageError("PREVIEW_NOT_FOUND",
                               diagnostic=FailureEvidence("resolve_preview_cache", "lookup_missing"))
        return _png_response(file_chain.display_cached(storage, body.image_path, body.cache_node, port, request))
    path = resolve_file(storage, body.image_path)
    info, _ = inspect_fits(path)
    png, _ = render_source(path, request)
    return _png_response({"width": info.width, "height": info.height, "channels": info.channels,
                          "bitpix": info.bitpix, "png": png})


def get_preview_settings(storage, _call):
    return settings.get_settings(storage)


def set_preview_settings(storage, call):
    return settings.update_canvas_settings(storage, call.body.expected_revision, call.body.canvas.model_dump(),
                                           call.body.default_factor)


def retire_node_result(storage, call, bundle):
    owner = call.path.owner
    previews = bundle.previews if bundle is not None else None
    if previews is not None:
        previews.forget_current(owner)
    storage.node_results.retire(owner)
    return {}


def _settings_error(exc, _location):
    errors = exc.errors(include_input=False, include_url=False)
    if any(len(error["loc"]) == 1 and error["type"] in {"missing", "extra_forbidden"} for error in errors):
        return StorageError("INVALID_REQUEST")
    if any(error["loc"] and error["loc"][0] in {"canvas", "default_factor"} for error in errors):
        return StorageError("INVALID_PREVIEW_RESOLUTION")
    if all(error["loc"] == ("expected_revision",) for error in errors):
        return StorageError("REVISION_CONFLICT",
                            diagnostic=FailureEvidence("save_preview_settings", "revision_mismatch"))
    return StorageError("INVALID_REQUEST")


class Edge(InputModel):
    node: str
    port: str


class SnapshotNode(InputModel):
    type: str
    inputs: dict[str, Edge | list[Edge] | str | bool | int | float | list[int] | list[list[int]] | None]


class PreviewTarget(InputModel):
    node: str
    port: str
    direction: Literal["input", "output"]
    frame: str | None = None
    mode: Literal["normal", "strong", "none"] = "normal"
    linked: bool = True
    members_only: bool = False
    compare_input: str | None = None


class PreviewRequest(InputModel):
    tab: CanonicalId
    sequence: int | None = Field(default=None, ge=0)
    graph: dict[str, SnapshotNode]
    binning: Literal[1, 2, 4, 8, 16]
    target: PreviewTarget


class PreviewResponse(OutputModel):
    file_count: int | None = None
    frames: list[dict[str, str]]
    image: str | None = None
    before: str | None = None
    aligned: bool = False
    independent_stretch: bool = False
    original: tuple[int, int] | None = None
    dimensions: tuple[int, int] | None = None
    frame: str | None = None
    version: str | None = None
    failures: list[dict] = Field(default_factory=list)
    total: int = 0


async def declared_preview(storage, call, request, *, previews):
    """Sync the declared graph and serve one selected frame under the request lease."""
    body = call.body
    store = storage.node_results
    with store.lock:
        store.check_active(tab_node_scope(body.tab, body.target.node))
        service = getattr(store, "declared_preview", None)
        if service is None:
            entries = tuple(item for item in previews.values() if isinstance(item, Registration))
            store.declared_preview = service = PreviewService(storage, entries)
    graph = {key: Node(item.type, {
        name: Link(value.node, value.port) if isinstance(value, Edge) else
        tuple(Link(edge.node, edge.port) for edge in value) if isinstance(value, list) and value and isinstance(value[0], Edge) else value
        for name, value in item.inputs.items()
    }) for key, item in body.graph.items()}
    if body.target.members_only:
        items = await service.candidates(body.tab, body.target.node, body.target.port, (graph, body.binning))
        return PreviewResponse(frames=items, total=len(items))
    snapshot = service.update(body.tab, graph, binning=body.binning, sequence=body.sequence)
    target = body.target

    async def render():
        frames, image, before, file_count = await service.browse(
            body.tab, target.node, target.port, target.direction, target.frame,
            target.mode, target.linked, target.compare_input, snapshot=snapshot,
        )
        if image is None:
            return {"frames": frames, "file_count": file_count}
        independent = bool(before and before.curve.channels != image.curve.channels)
        return PreviewResponse(frames=frames, file_count=file_count, independent_stretch=independent, image=b64encode(image.png).decode("ascii"),
                               before=b64encode(before.png).decode("ascii") if before else None,
                               aligned=bool(before and not independent and before.dimensions == image.dimensions
                                            and before.original == image.original),
                               original=image.original, dimensions=image.dimensions, frame=image.frame_id,
                               version=image.version, total=image.total,
                               failures=[asdict(item) for item in image.failures])

    task = asyncio.create_task(render())
    try:
        while not task.done():
            await asyncio.wait([task], timeout=0.2)
            if request.transport is None or request.transport.is_closing():
                raise StorageError("OPERATION_CANCELLED", f"Preview reader disconnected for {target.node}/{target.port}")
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def routes(runtime):
    policy = {"group": "workflow_preview", "auth": "storage"}
    # The API inventory also registers routes with a metadata-only runtime.
    previews = getattr(runtime, "previews", {})
    # The host runtime owns the optional bundle; the storage runtime never sees it.
    bundle = runtime.processing_bundle
    return [
        RouteSpec("POST", "/node-components/preview", partial(declared_preview, previews=previews),
                  raw=True, body_model=PreviewRequest, body_required=True, json_limit=4194304,
                  response_model=PreviewResponse, **policy),
        RouteSpec("GET", "/node-components/widgets",
                  partial(get_node_widgets, previews=previews),
                  response_model=NodeWidgets, requires_storage=False, **policy),
        RouteSpec("POST", "/node-components/fits-preview",
                  partial(display_fits_preview, previews=previews),
                  body_model=FitsPreviewInput, body_required=True, **policy),
        RouteSpec("GET", "/previews/settings", get_preview_settings, response_model=PreviewSettings, **policy),
        RouteSpec("PUT", "/previews/settings", set_preview_settings, body_model=UpdatePreviewSettings,
                  response_model=PreviewSettings, body_required=True, validation_error=_settings_error, **policy),
        RouteSpec("DELETE", "/node-results/{owner}", partial(retire_node_result, bundle=bundle),
                  path_model=ResultOwner, response_model=Empty, **policy),
    ]
