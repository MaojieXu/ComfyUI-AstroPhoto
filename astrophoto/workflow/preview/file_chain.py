"""Cache and render the Core file source preview."""

from base64 import b64encode
from contextlib import contextmanager
from typing import Annotated, Literal

from pydantic import Field

from ...api.contract import CanonicalId, InputModel
from ...core.errors import StorageError
from ...storage.manager import stage_copy
from ...storage.node_results import tab_node_scope
from ..execution.inputs import resolve_file
from .file_cache import input_frame, output_frames
from .stretch import render_preview_png


class CacheNode(InputModel):
    tab_id: CanonicalId
    node_id: Annotated[str, Field(min_length=1, max_length=256)]
    node_type: Annotated[str, Field(min_length=1, max_length=256)]


@contextmanager
def _preview_operation(storage, checkpoint):
    while not storage.formal_processing.acquire(timeout=0.1):
        checkpoint()
    try:
        checkpoint()
        yield
    finally:
        storage.formal_processing.release()


def display_cached(storage, source, cache, definition, factor, linked, mode: Literal["none", "normal", "strong"]):
    """Render the file source preview from its own reduced linear cache."""
    scope = tab_node_scope(cache.tab_id, cache.node_id)
    node = storage.node_results.for_scope(scope)

    def checkpoint():
        if storage.closing.is_set():
            raise StorageError("OPERATION_CANCELLED")
        storage.node_results.check_active(scope)

    with _preview_operation(storage, checkpoint), storage.node_results.use(scope):
        path = resolve_file(storage, source)
        if path.is_relative_to(storage.node_results.root):
            parts = path.relative_to(storage.node_results.root).parts
            if parts[0].startswith("tab-") and parts[0] != "tab-" + cache.tab_id:
                raise StorageError("INVALID_STORAGE_PATH")
        frame = input_frame(node, definition.inputs[0], path, factor, checkpoint)

        def copy(destinations):
            for destination in destinations.values():
                stage_copy(frame.path, destination, list(frame.info.revision), checkpoint)

        outputs = output_frames(node, (frame.path, frame.info.revision), definition.outputs, copy, checkpoint)
        frame = next(iter(outputs.values()))
        png, _ = render_preview_png(frame.path, linked=linked, auto_stretch=mode != "none",
                                    background_target=0.45 if mode == "strong" else 0.25, checkpoint=checkpoint)
        return {"width": frame.info.width, "height": frame.info.height, "channels": frame.info.channels,
                "png": b64encode(png).decode("ascii")}
