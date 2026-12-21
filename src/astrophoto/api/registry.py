"""Explicit production route composition. The host installs the batch once."""

from collections.abc import Sequence

from ..app import Application
from .router import Route
from .routes import asset_preview, assets, cache, equipment, equipment_setups, media, media_management
from .routes.environment import environment_routes
from .routes.node_preview import routes as node_preview_routes
from .routes.software import software_routes
from .routes.status import runtime_routes
from .routes.workflow import workflow_routes

_GROUPS = {
    "canvas_cache": cache.routes,
    "equipment": equipment.routes,
    "equipment_setups": equipment_setups.routes,
    "asset_statistics": assets.statistics_routes,
    "asset_preview": asset_preview.routes,
    "assets": assets.query_routes,
    "asset_edit": assets.edit_routes,
    "asset_frame_exclusion": assets.frame_exclusion_routes,
    "asset_relations": assets.relation_routes,
    "asset_import": media.import_routes,
    "tasks": media.task_routes,
    "asset_open_folder": media_management.open_folder_routes,
    "asset_delete": media_management.asset_delete_routes,
    "asset_frame_delete": media_management.frame_delete_routes,
    "asset_repair": media_management.repair_routes,
    "asset_export": media_management.export_routes,
}


def build_routes[T](app: Application[T], *, extra: Sequence[Route] = (), groups: Sequence[str] | None = None) -> list[Route]:
    """Publish capabilities only for complete groups installed in this batch."""
    selected = tuple(_GROUPS) if groups is None else tuple(groups)
    if not app.production_services:
        selected = ()
    business = [route for key in selected for route in _GROUPS[key]()]
    if "canvas_cache" in selected:
        business.extend(node_preview_routes(app.environment))
    capabilities = selected
    if {"assets", "asset_import", "tasks"}.issubset(selected):
        capabilities += ("asset_append", "asset_library_copy")
    settings = environment_routes(app.environment) if app.environment else []
    if app.environment:
        settings.extend(software_routes(app.software))
    bridge = workflow_routes(app.workflow) if app.workflow else []
    return [*runtime_routes(app, capabilities), *settings, *business, *bridge, *extra]
