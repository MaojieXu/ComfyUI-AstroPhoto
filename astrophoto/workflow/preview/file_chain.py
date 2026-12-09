"""Cache and render the Core file source preview."""

from contextlib import contextmanager
from time import monotonic
from typing import Annotated

from pydantic import Field

from ...api.contract import CanonicalId, InputModel
from ...core.errors import FailureEvidence, StorageError
from ...storage.node_results import tab_node_scope
from ..execution.inputs import resolve_file
from .display import DisplayRequest, render_cached
from .file_cache import forget, input_frame


class CacheNode(InputModel):
    tab_id: CanonicalId
    node_id: Annotated[str, Field(min_length=1, max_length=256)]
    node_type: Annotated[str, Field(min_length=1, max_length=256)]


PREVIEW_LOCK_TIMEOUT_SECONDS = 30.0


@contextmanager
def _preview_operation(storage, checkpoint):
    deadline = monotonic() + PREVIEW_LOCK_TIMEOUT_SECONDS
    while not storage.formal_processing.acquire(timeout=0.1):
        checkpoint()
        if monotonic() >= deadline:
            raise StorageError(
                "STORAGE_BUSY", "A formal result is still being published for this node",
                diagnostic=FailureEvidence("preview_lock", "result_cache_busy"))
    try:
        checkpoint()
        yield
    finally:
        storage.formal_processing.release()


def display_cached(storage, source, cache, port, request: DisplayRequest):
    """Render the file source preview from its own reduced linear cache."""
    scope = tab_node_scope(cache.tab_id, cache.node_id)
    node = storage.node_results.for_scope(scope)

    def checkpoint():
        if storage.closing.is_set():
            raise StorageError("OPERATION_CANCELLED",
                               diagnostic=FailureEvidence("generate_preview", "storage_closing"))
        storage.node_results.check_active(scope)

    with _preview_operation(storage, checkpoint), storage.node_results.use(scope):
        path = resolve_file(storage, source)
        if path.is_relative_to(storage.node_results.root):
            parts = path.relative_to(storage.node_results.root).parts
            if parts[0].startswith("tab-") and parts[0] != "tab-" + cache.tab_id:
                raise StorageError("INVALID_STORAGE_PATH",
                                   diagnostic=FailureEvidence("authorize_cache_source", "result_path_unavailable"))
        frame = input_frame(node, port, path, request.factor or 1, checkpoint)
        try:
            png, _ = render_cached(frame.path, request, checkpoint=checkpoint)
        except StorageError as error:
            if error.code != "FITS_INVALID":
                raise
            # A cached file that cannot be read must not stay pinned by its index entry.
            forget(node, port, path)
            frame = input_frame(node, port, path, request.factor or 1, checkpoint)
            png, _ = render_cached(frame.path, request, checkpoint=checkpoint)
        return {"width": frame.info.width, "height": frame.info.height, "channels": frame.info.channels,
                "bitpix": frame.info.bitpix, "png": png}
