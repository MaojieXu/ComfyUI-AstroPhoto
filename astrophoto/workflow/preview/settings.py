"""Read and update workflow preview canvas settings through storage revisions."""

from ...core.config import CANVAS_PREVIEW_MAX, CANVAS_PREVIEW_MIN, canvas_preview
from ...storage.config import load_storage_settings


def _payload(settings):
    return {"canvas": canvas_preview(settings), "canvas_min": CANVAS_PREVIEW_MIN, "canvas_max": CANVAS_PREVIEW_MAX,
            "revision": settings["revision"]}


def get_settings(storage):
    return _payload(load_storage_settings(storage.root))


def update_canvas_settings(storage, expected_revision, canvas):
    return _payload(storage.update_settings(expected_revision, preview_canvas=canvas))
