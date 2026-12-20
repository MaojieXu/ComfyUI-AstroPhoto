"""Public contracts for workflow previews and result retirement."""

import asyncio
from base64 import b64encode
from dataclasses import asdict
from functools import partial
from typing import Literal

from pydantic import Field

from ...api.contract import Empty, InputModel, OutputModel, RouteSpec
from ...core.errors import FailureEvidence, StorageError
from .service import get_preview_service, snapshot_graph
from . import settings
from .schemas import Snapshot, PreviewSettings, ResultOwner, UpdatePreviewSettings


class DeclaredWidget(OutputModel):
    node_type: str
    mode: Literal["declared"]
    definition: dict
    zh: dict


class NodeWidgets(OutputModel):
    nodes: list[DeclaredWidget]


def get_node_widgets(_lifecycle, _call, *, previews):
    return NodeWidgets(nodes=[
        DeclaredWidget(node_type=node_id, mode="declared", definition=registration.describe(),
                       zh=registration.describe("zh-CN"))
        for node_id, registration in previews.items()
    ])


def get_preview_settings(storage, _call):
    return settings.get_settings(storage)


def set_preview_settings(storage, call):
    return settings.update_canvas_settings(storage, call.body.expected_revision, call.body.canvas.model_dump(),
                                           call.body.default_factor)


def retire_node_result(storage, call):
    storage.node_results.retire(call.path.owner)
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


class PreviewTarget(InputModel):
    node: str
    port: str
    direction: Literal["input", "output"]
    frame: str | None = None
    mode: Literal["normal", "strong", "none"] = "normal"
    linked: bool = True
    members_only: bool = False
    compare_input: str | None = None


class PreviewRequest(Snapshot):
    target: PreviewTarget


class CropPlacement(OutputModel):
    input_version: str
    input_original: tuple[int, int]
    input_dimensions: tuple[int, int]
    rect: tuple[int, int, int, int]


class PreviewResponse(OutputModel):
    placement: CropPlacement | None = None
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
    service = get_preview_service(storage, previews, body.tab, body.target.node)
    graph = snapshot_graph(body)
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
                               placement=CropPlacement(input_version=before.version, input_original=before.original,
                                                       input_dimensions=before.dimensions,
                                                       rect=image.placement) if before and image.placement else None,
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
    return [
        RouteSpec("POST", "/node-components/preview", partial(declared_preview, previews=previews),
                  raw=True, body_model=PreviewRequest, body_required=True, json_limit=4194304,
                  response_model=PreviewResponse, **policy),
        RouteSpec("GET", "/node-components/widgets",
                  partial(get_node_widgets, previews=previews),
                  response_model=NodeWidgets, requires_storage=False, **policy),
        RouteSpec("GET", "/previews/settings", get_preview_settings, response_model=PreviewSettings, **policy),
        RouteSpec("PUT", "/previews/settings", set_preview_settings, body_model=UpdatePreviewSettings,
                  response_model=PreviewSettings, body_required=True, validation_error=_settings_error, **policy),
        RouteSpec("DELETE", "/node-results/{owner}", retire_node_result,
                  path_model=ResultOwner, response_model=Empty, **policy),
    ]
