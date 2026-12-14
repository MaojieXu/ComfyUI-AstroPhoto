"""Public contracts for workflow previews and result retirement."""

from functools import partial
from typing import Annotated, Literal

from aiohttp import web
from pydantic import Field, StrictBool, field_validator

from ...api.contract import Empty, InputModel, OutputModel, RouteSpec
from ...assets.fits import inspect_fits
from ...core.errors import FailureEvidence, StorageError
from ..execution.inputs import resolve_file
from ..registry import Registration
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


class NodeWidgets(OutputModel):
    nodes: list[Annotated[NodeWidget | FileNodeWidget, Field(discriminator="mode")]]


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
            # The existing file widget consumes one source slot until the component renderer lands.
            nodes.append(FileNodeWidget(
                node_type=node_id, mode="files", origin="source", port=declaration.node.outputs[0].id,
                source_slot=0, result_key=None, cached=True,
                inspector=InspectorBinding(analysis=["source", "size", "channels", "bitpix", "stretch"],
                                           parameters=["stretch_mode", "linked", "factor"]),
            ))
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
            port = next(field.id for field in declaration.node.inputs if field.type == "ASTRO_FILE_SOURCE")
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


def routes(runtime):
    policy = {"group": "workflow_preview", "auth": "storage"}
    # The API inventory also registers routes with a metadata-only runtime.
    previews = getattr(runtime, "previews", {})
    # The host runtime owns the optional bundle; the storage runtime never sees it.
    bundle = runtime.processing_bundle
    return [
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
