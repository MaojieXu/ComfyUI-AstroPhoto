"""Public contracts for workflow previews and result retirement."""

from base64 import b64encode
from functools import partial
from typing import Annotated, Literal

from pydantic import Field, StrictBool, field_validator

from ...api.contract import Empty, InputModel, OutputModel, RouteSpec
from ...assets.fits import inspect_fits
from ...core.config import DEFAULT_PREVIEW_LONGEST_EDGE
from ...core.errors import StorageError
from ..execution.inputs import resolve_file
from . import candidates, file_chain, settings
from .schemas import PreviewSettings, ResultOwner, UpdatePreviewSettings
from .stretch import render_preview_png


class NodeWidget(OutputModel):
    node_type: str
    mode: Literal["input", "output", "both"]
    port: str
    rectangle: str | None
    point: str | None
    output_port: str | None = None


class FileNodeWidget(OutputModel):
    node_type: str
    mode: Literal["files"]
    origin: Literal["source", "inputs", "result"]
    port: str | None
    source_slot: int | None
    selection: str | None
    result_key: str | None
    cached: bool
    action: Literal["copy"] | None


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


class FitsPreview(OutputModel):
    width: int
    height: int
    channels: int
    png: str


def get_node_widgets(_lifecycle, _call, *, previews):
    nodes = []
    for node_id, declaration in previews.items():
        preview = declaration.preview
        if preview.mode == "files":
            slot = None
            if preview.origin == "source":
                slot = next(index for index, port in enumerate(declaration.outputs) if port.id == preview.port)
            nodes.append(FileNodeWidget(
                node_type=node_id, mode="files", origin=preview.origin, port=preview.port,
                source_slot=slot, selection=preview.selection, result_key=preview.result_key,
                cached=preview.cache_input is not None, action=preview.action,
            ))
        elif preview.mode != "candidate":
            nodes.append(NodeWidget(
                node_type=node_id, mode=preview.mode, port=preview.port, rectangle=preview.rectangle,
                point=preview.point, output_port=preview.output_port,
            ))
    return {"nodes": nodes}


def display_fits_preview(storage, call, *, previews=None):
    body = call.body
    if body.cache_node is not None:
        node_type = body.cache_node.node_type
        declaration = (previews or {}).get(node_type)
        preview = declaration.preview if declaration else None
        port = preview.cache_input if preview else None
        if port is None and preview and preview.mode == "input":
            port = preview.port
        if port is None:
            raise StorageError("PREVIEW_NOT_FOUND")
        mode = body.display_stretch_mode or ("normal" if body.display_auto_stretch else "none")
        return file_chain.display_cached(storage, body.image_path, body.cache_node, port,
                                         body.display_factor or 1, body.display_linked, mode)
    path = resolve_file(storage, body.image_path)
    info, _ = inspect_fits(path)
    png, _ = render_preview_png(
        path, resize_factor=body.display_factor or 1,
        longest_edge=DEFAULT_PREVIEW_LONGEST_EDGE if body.display_factor is None else None,
        linked=body.display_linked,
        auto_stretch=body.display_auto_stretch if body.display_stretch_mode is None else body.display_stretch_mode != "none",
        background_target=0.45 if body.display_stretch_mode == "strong" else 0.25,
        resize_before_stretch=True,
    )
    return {"width": info.width, "height": info.height, "channels": info.channels,
            "png": b64encode(png).decode("ascii")}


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
        return StorageError("REVISION_CONFLICT")
    return StorageError("INVALID_REQUEST")


def routes(runtime):
    policy = {"group": "workflow_preview", "auth": "storage"}
    # The API inventory also registers routes with a metadata-only runtime.
    previews = getattr(runtime, "previews", {})
    declarations = {node_id: node for node_id, node in previews.items() if node.preview.mode == "candidate"}
    # The host runtime owns the optional bundle; the storage runtime never sees it.
    bundle = runtime.processing_bundle
    return [
        RouteSpec("GET", "/node-components/widgets",
                  partial(get_node_widgets, previews=previews),
                  response_model=NodeWidgets, requires_storage=False, **policy),
        RouteSpec("POST", "/node-components/fits-preview",
                  partial(display_fits_preview, previews=previews),
                  body_model=FitsPreviewInput, response_model=FitsPreview, body_required=True, **policy),
        RouteSpec("GET", "/previews/nodes", partial(candidates.discover, candidates=declarations),
                  response_model=candidates.PreviewNodes, requires_storage=False, **policy),
        RouteSpec("POST", "/previews/nodes/{node_type}", partial(candidates.run, candidates=declarations),
                  path_model=candidates.PreviewNodePath, body_model=candidates.PreviewCandidateInput,
                  response_model=candidates.PreviewImages, body_required=True, raw=True, **policy),
        RouteSpec("GET", "/previews/settings", get_preview_settings, response_model=PreviewSettings, **policy),
        RouteSpec("PUT", "/previews/settings", set_preview_settings, body_model=UpdatePreviewSettings,
                  response_model=PreviewSettings, body_required=True, validation_error=_settings_error, **policy),
        RouteSpec("DELETE", "/node-results/{owner}", partial(retire_node_result, bundle=bundle),
                  path_model=ResultOwner, response_model=Empty, **policy),
    ]
