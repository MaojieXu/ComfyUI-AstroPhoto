"""Explicit production route composition. The host installs the batch once."""

from collections.abc import Sequence

from ..app import AstroPhotoApplication
from .router import HttpRouteDefinition
from .routes import asset_preview, assets, cache, equipment, equipment_setups, media, media_management
from .routes.environment import build_environment_routes
from .routes.node_preview import build_node_preview_routes
from .routes.resources import build_resource_routes
from .routes.recovery import build_recovery_routes
from .routes.software import build_software_routes
from .routes.status import build_runtime_routes
from .routes.storage_management import build_storage_routes
from .routes.workflow import build_workflow_routes

ROUTE_GROUP_FACTORIES = {
    "canvas_cache": cache.build_cache_routes,
    "storage_management": build_storage_routes,
    "equipment": equipment.build_equipment_routes,
    "equipment_setups": equipment_setups.build_equipment_setup_routes,
    "asset_statistics": assets.build_statistics_routes,
    "asset_preview": asset_preview.build_asset_preview_routes,
    "assets": assets.build_query_routes,
    "asset_edit": assets.build_edit_routes,
    "asset_frame_exclusion": assets.build_frame_exclusion_routes,
    "asset_relations": assets.build_relation_routes,
    "asset_import": media.build_import_routes,
    "tasks": media.build_task_routes,
    "asset_open_folder": media_management.build_open_folder_routes,
    "asset_delete": media_management.build_asset_delete_routes,
    "asset_frame_delete": media_management.build_frame_delete_routes,
    "asset_repair": media_management.build_repair_routes,
    "asset_export": media_management.build_export_routes,
}


def build_http_routes[T](
    bound_application_instance: AstroPhotoApplication[T],
    *,
    extra_route_definitions: Sequence[HttpRouteDefinition] = (),
    selected_group_names: Sequence[str] | None = None,
) -> list[HttpRouteDefinition]:
    """Publish capabilities only for complete groups installed in this batch.

    Args:
        bound_application_instance: Application owning services and route groups.
        extra_route_definitions: Host-supplied route declarations appended to the batch.
        selected_group_names: Optional group subset; defaults to every published group.

    Returns:
        Complete HTTP route definition batch for the selected capabilities.
    """
    selected_route_groups = tuple(ROUTE_GROUP_FACTORIES) if selected_group_names is None else tuple(selected_group_names)
    if not bound_application_instance.is_production_services_enabled:
        selected_route_groups = ()
    business_http_routes = [
        http_route_definition
        for route_group_name in selected_route_groups
        for http_route_definition in ROUTE_GROUP_FACTORIES[route_group_name]()
    ]
    if "canvas_cache" in selected_route_groups:
        business_http_routes.extend(build_node_preview_routes())
    advertised_capability_names = selected_route_groups
    if {"assets", "asset_import", "tasks"}.issubset(selected_route_groups):
        advertised_capability_names += ("asset_append", "asset_library_copy")
    settings_http_routes: list[HttpRouteDefinition] = []
    environment_settings_service = bound_application_instance.environment_settings_service
    if 'storage_management' in selected_route_groups:
        settings_http_routes.extend(build_recovery_routes(bound_application_instance.offline_recovery_service))
    if environment_settings_service:
        settings_http_routes.extend(build_environment_routes(environment_settings_service))
        settings_http_routes.extend(build_resource_routes(bound_application_instance.runtime_resource_manager))
        settings_http_routes.extend(build_software_routes(bound_application_instance.software_registry_service))
    workflow_http_routes = (
        build_workflow_routes(bound_application_instance.workflow_router_service)
        if bound_application_instance.workflow_router_service
        else []
    )
    return [
        *build_runtime_routes(bound_application_instance, advertised_capability_names),
        *settings_http_routes,
        *business_http_routes,
        *workflow_http_routes,
        *extra_route_definitions,
    ]
