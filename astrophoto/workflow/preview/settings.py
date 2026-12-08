"""Read and update workflow preview canvas settings through storage revisions."""

from ...core.config import CANVAS_PREVIEW_MAX, CANVAS_PREVIEW_MIN, canvas_preview
from ...storage.config import load_storage_settings


def _payload(settings):
    return {"canvas": canvas_preview(settings), "canvas_min": CANVAS_PREVIEW_MIN, "canvas_max": CANVAS_PREVIEW_MAX,
            "revision": settings["revision"], "default_factor": settings.get("preview", {}).get("default_factor", 2)}


def get_settings(storage):
    return _payload(load_storage_settings(storage.root))


def update_canvas_settings(storage, expected_revision, canvas, default_factor=None):
    return _payload(storage.update_settings(expected_revision, preview_canvas=canvas, preview_default_factor=default_factor))
