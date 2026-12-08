"""Run the explicitly declared candidate of a registered single-frame FITS node."""

import asyncio
from base64 import b64encode
from threading import Event
from typing import Annotated, Literal

from pydantic import Field, StrictBool, field_validator

from ...api.contract import InputModel, OutputModel
from ...assets.fits import inspect_fits
from ...core.errors import StorageError
from ...storage.manager import fingerprint, source_stat
from ...storage.paths import checked_path
from ..execution.inputs import resolve_file
from ..node_definition import NodeDefinition, PreviewConfig
from .stretch import render_preview_png


class PreviewNodePath(InputModel):
    node_type: Annotated[str, Field(min_length=1, max_length=256)]


class PreviewCandidateInput(InputModel):
    image_path: Annotated[str, Field(min_length=1, max_length=32767)]
    parameters: dict[str, bool | int | Annotated[float, Field(allow_inf_nan=False)] | str]
    display_factor: Literal[1, 2, 4, 8, 16]
    display_linked: StrictBool

    @field_validator("display_factor", mode="before")
    @classmethod
    def _strict_factor(cls, value):
        if type(value) is not int:
            raise ValueError("display_factor must be an integer")
        return value


class PreviewNode(OutputModel):
    node_type: str
    trigger: Literal["parameter_change", "execution"]
    source_input: str
    parameters: list[str]


class PreviewNodes(OutputModel):
    nodes: list[PreviewNode]


class PreviewImages(OutputModel):
    before_png: str
    after_png: str


def registered_candidates(node_types):
    candidates = {}
    for node_type in node_types:
        declaration = getattr(node_type, "astrophoto_definition", None)
        if not isinstance(declaration, NodeDefinition):
            continue
        preview = declaration.preview
        if not isinstance(preview, PreviewConfig) or preview.candidate is None:
            continue
        if preview.trigger != "parameter_change":
            raise ValueError(f"{declaration.node_id} candidate requires the parameter_change trigger")
        if (len(declaration.inputs) != 1 or declaration.inputs[0].id != preview.source_input
                or declaration.inputs[0].build().io_type != "IMAGE_PATH"):
            raise ValueError(f"{declaration.node_id} candidate requires one IMAGE_PATH input")
        if declaration.node_id in candidates:
            raise ValueError(f"Duplicate preview declaration for {declaration.node_id}")
        candidates[declaration.node_id] = declaration
    return candidates


def discover(_lifecycle, _call, *, candidates):
    return {"nodes": [
        {"node_type": node_id, "trigger": declaration.preview.trigger,
         "source_input": declaration.preview.source_input,
         "parameters": [parameter.id for parameter in declaration.parameters]}
        for node_id, declaration in candidates.items()
    ]}


async def run(storage, call, request, *, candidates):
    cancelled = Event()
    transport = request.transport

    def disconnected():
        return cancelled.is_set() or transport is None or transport.is_closing()

    try:
        return await asyncio.to_thread(_run, storage, call, candidates, disconnected)
    except asyncio.CancelledError:
        cancelled.set()
        raise


def _run(storage, call, candidates, disconnected):
    declaration = candidates.get(call.path.node_type)
    if declaration is None:
        raise StorageError("PREVIEW_NOT_FOUND")
    body = call.body
    if set(body.parameters) != {parameter.id for parameter in declaration.parameters}:
        raise StorageError("INVALID_REQUEST", "Supply the declared preview parameters")

    def checkpoint():
        if storage.closing.is_set() or disconnected():
            raise StorageError("OPERATION_CANCELLED")

    # The storage close path holds the same lock while releasing Cache resources.
    if not storage.formal_processing.acquire(blocking=False):
        raise StorageError("STORAGE_BUSY")
    try:
        checkpoint()
        source = resolve_file(storage, body.image_path)
        info, _ = inspect_fits(source)
        factor, linked = body.display_factor, body.display_linked
        with storage.cache.scratch(info.scratch_bytes, prefix="node-preview-", files=("candidate.fit",)) as work:
            candidate = work / "candidate.fit"
            before, stretch = render_preview_png(source, resize_factor=factor, linked=linked, checkpoint=checkpoint)
            declaration.preview.candidate(source, candidate, checkpoint, **body.parameters)
            after, _ = render_preview_png(checked_path(candidate), resize_factor=factor, stretch=stretch,
                                          checkpoint=checkpoint)
            if tuple(fingerprint(source_stat(source))) != info.revision:
                raise StorageError("SOURCE_CHANGED")
    finally:
        storage.formal_processing.release()
    return {"before_png": b64encode(before).decode("ascii"), "after_png": b64encode(after).decode("ascii")}
