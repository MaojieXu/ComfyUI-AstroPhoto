"""Public contracts for workflow preview settings and result retirement."""

from functools import partial

from ...api.contract import Empty, RouteSpec
from ...core.errors import StorageError
from . import candidates, settings
from .schemas import PreviewSettings, ResultOwner, UpdatePreviewSettings


def get_preview_settings(storage, _call):
    return settings.get_settings(storage)


def set_preview_settings(storage, call):
    return settings.update_canvas_settings(storage, call.body.expected_revision, call.body.canvas.model_dump())


def retire_node_result(storage, call):
    owner = call.path.owner
    bundle = storage.processing_bundle
    if bundle is not None and bundle.previews is not None:
        bundle.previews.forget_current(owner)
    storage.node_results.retire(owner)
    return {}


def _settings_error(exc, _location):
    errors = exc.errors(include_input=False, include_url=False)
    if any(len(error["loc"]) == 1 and error["type"] in {"missing", "extra_forbidden"} for error in errors):
        return StorageError("INVALID_REQUEST")
    if any(error["loc"] and error["loc"][0] == "canvas" for error in errors):
        return StorageError("INVALID_PREVIEW_RESOLUTION")
    if all(error["loc"] == ("expected_revision",) for error in errors):
        return StorageError("REVISION_CONFLICT")
    return StorageError("INVALID_REQUEST")


def routes(runtime):
    policy = {"group": "workflow_preview", "auth": "storage"}
    declarations = getattr(runtime, "preview_candidates", {})
    return [
        RouteSpec("GET", "/previews/nodes", partial(candidates.discover, candidates=declarations),
                  response_model=candidates.PreviewNodes, requires_storage=False, **policy),
        RouteSpec("POST", "/previews/nodes/{node_type}", partial(candidates.run, candidates=declarations),
                  path_model=candidates.PreviewNodePath, body_model=candidates.PreviewCandidateInput,
                  response_model=candidates.PreviewImages, body_required=True, raw=True, **policy),
        RouteSpec("GET", "/previews/settings", get_preview_settings, response_model=PreviewSettings, **policy),
        RouteSpec("PUT", "/previews/settings", set_preview_settings, body_model=UpdatePreviewSettings,
                  response_model=PreviewSettings, body_required=True, validation_error=_settings_error, **policy),
        RouteSpec("DELETE", "/node-results/{owner}", retire_node_result, path_model=ResultOwner,
                  response_model=Empty, **policy),
    ]
