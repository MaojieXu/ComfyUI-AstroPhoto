"""HTTP operations offered by the storage capability."""

from aiohttp import web

from ..api.contract import Empty, IdPath, RouteSpec
from ..host.native_dialog import pick
from . import schemas
from .paths import list_local_directory


BASE = "/astrophoto/v1"


def native_picker(_service, call):
    return pick(kind=call.body.kind, language=call.body.language)


def snapshot(lifecycle, _call):
    result, service = lifecycle.view()
    if service is not None:
        result.update(service.snapshot(result["data_root"]["source"]))
        result["operations"] = service.operations.recent()
    return result


def lifecycle_status(lifecycle, _call):
    return lifecycle.status()


def unauthorized_snapshot(request_id):
    return web.json_response({"status": "unavailable",
                              "reason": "UNAUTHORIZED_STORAGE_OPERATION",
                              "capabilities": {"write": False, "import": False},
                              "request_id": request_id}, headers={"Cache-Control": "no-store"})


def open_storage(lifecycle, _call):
    return lifecycle.open()


def recover_database(lifecycle, call):
    return lifecycle.recover_database(call.body.source_path)


def reset_storage(lifecycle, call):
    return lifecycle.reset(call.body.backup_directory, call.body.backup_id)


def acknowledge_notices(lifecycle, call):
    return lifecycle.acknowledge_notices(call.body.notice_ids)


def list_operations(service, _call):
    return {"operations": service.operations.recent_receipts()}


def init_storage(service, _call):
    return service.ensure_layout()


def settings(service, call):
    body = call.body.model_dump(exclude_unset=True)
    return service.update_settings(
        body["expected_revision"],
        workspace=body.get("workspace", {}).get("default_workspace_id"),
        cache=body.get("cache", {}).get("max_size_gb"),
    )


def add_location(service, call):
    return service.workspaces.register(call.body.path, call.body.name)


def collection_folder(service, call):
    return {"path": str(service.assets.resolve_collection_folder(call.path.id))}


def browse_directories(_service, call):
    return list_local_directory(call.query.path, include_files=call.query.files == "1")


def update_location(service, call):
    changes = call.body.model_dump(exclude={"expected_revision"}, exclude_unset=True)
    return service.workspaces.update(call.path.id, call.body.expected_revision, **changes)


def validate_location(service, call):
    return service.workspaces.validate(call.path.id)


def relocate(service, call):
    return service.workspaces.relocate(call.path.id, call.body.new_path, allow_partial=call.body.allow_partial)


def remove_location(service, call):
    fields_set = call.body.model_fields_set
    if "target_workspace_id" not in fields_set:
        return service.workspaces.remove(call.path.id, call.body.expected_revision)
    return service.migrations.remove_location(call.path.id, call.body.expected_revision, call.body.target_workspace_id)


def configure_cache(service, call):
    return service.cache.configure(call.body.path, call.body.max_size_gb, call.body.expected_revision)


def clear_cache(service, call):
    return service.cache.clear_owned_cache(call.body.scope)


def update_volume(service, call):
    return service.capacity.configure(call.path.id, call.body.quota_bytes, call.body.expected_revision)


def update_location_policy(service, call):
    return service.capacity.update_location_policy(order=call.body.order, quotas=call.body.quotas,
                                                   revision=call.body.expected_revision)


def start_migration(service, call):
    return {"operation_id": service.migrations.start(call.body.model_dump())}


def migration_preflight(service, call):
    return service.migrations.preflight(call.body.model_dump())


def data_root_preflight(service, call):
    from .data_root import DataRoots

    return DataRoots(service.root).plan(service.root, call.body.target_path)


def data_root_move(lifecycle, call):
    return lifecycle.relocate(call.body.target_path)


def discard_migration_target(service, call):
    return service.migrations.discard_target(call.path.id, confirm=call.body.confirm)


def migration_status(service, call):
    return service.operations.status(call.path.id, "migration")


def cancel_migration(service, call):
    return service.operations.cancel(call.path.id, "migration")


def retry_migration(service, call):
    return service.operations.retry(call.path.id, "migration")


def storage_routes():
    storage = {"group": "storage", "auth": "storage"}
    return [
        RouteSpec("GET", "/storage", snapshot, response_model=schemas.StorageStatus,
                  requires_storage=False, unauthorized_response=unauthorized_snapshot, **storage),
        RouteSpec("GET", "/storage/lifecycle", lifecycle_status, response_model=schemas.StorageStatus,
                  requires_storage=False, unauthorized_response=unauthorized_snapshot, quiet=True, **storage),
        RouteSpec("POST", "/storage/open", open_storage, body_model=Empty, response_model=schemas.StorageStatus,
                  requires_storage=False, caller="browser", group="storage", auth="storage_open",
                  status_from_result=lambda result: 200 if result["status"] == "ready" else 202),
        RouteSpec("POST", "/storage/recovery/database", recover_database, 202,
                  body_model=schemas.DatabaseRecovery, response_model=schemas.StorageStatus,
                  requires_storage=False, caller="browser", group="storage", auth="storage_open"),
        RouteSpec("POST", "/storage/reset", reset_storage, 202, body_model=schemas.StorageResetRequest,
                  response_model=schemas.StorageStatus, requires_storage=False, caller="browser",
                  group="storage", auth="storage_open"),
        RouteSpec("POST", "/storage/notices/acknowledge", acknowledge_notices,
                  body_model=schemas.NoticeAcknowledgement, response_model=schemas.NoticeAcknowledged,
                  requires_storage=False, caller="browser", group="storage", auth="storage_open"),
        RouteSpec("GET", "/storage/operations", list_operations, response_model=schemas.OperationList, quiet=True, **storage),
        RouteSpec("POST", "/storage/init", init_storage, body_model=Empty, body_required=True,
                  response_model=schemas.StorageLayoutReceipt, **storage),
        RouteSpec("PATCH", "/storage/settings", settings, body_model=schemas.SettingsUpdate,
                  response_model=schemas.StorageSettings, **storage),
        RouteSpec("PUT", "/storage/location-policy", update_location_policy, body_model=schemas.LocationPolicy,
                  response_model=schemas.Updated, **storage),
        RouteSpec("POST", "/storage/locations", add_location, 201, body_model=schemas.AddLocation,
                  response_model=schemas.LocationReceipt, **storage),
        RouteSpec("GET", "/storage/directories", browse_directories, query_model=schemas.DirectoryQuery,
                  response_model=schemas.DirectoryListing, **storage),
        RouteSpec("GET", "/storage/collection-folder/{id}", collection_folder, path_model=IdPath,
                  response_model=schemas.PathReceipt, **storage),
        RouteSpec("POST", "/storage/native-picker", native_picker, body_model=schemas.NativePickerRequest,
                  response_model=schemas.NativePickerPath | schemas.NativePickerPaths, requires_storage=False,
                  caller="browser", **storage),
        RouteSpec("PATCH", "/storage/locations/{id}", update_location, path_model=IdPath, body_model=schemas.UpdateLocation,
                  response_model=schemas.LocationReceipt, **storage),
        RouteSpec("DELETE", "/storage/locations/{id}", remove_location, path_model=IdPath, body_model=schemas.RemoveLocation,
                  response_model=schemas.LocationRemoval, **storage),
        RouteSpec("POST", "/storage/locations/{id}/validate", validate_location, path_model=IdPath,
                  response_model=schemas.LocationReceipt, **storage),
        RouteSpec("POST", "/storage/locations/{id}/relocate", relocate, path_model=IdPath, body_model=schemas.RelocateLocation,
                  response_model=schemas.LocationReceipt, **storage),
        RouteSpec("PATCH", "/storage/locations/{id}/volume", update_volume, path_model=IdPath,
                  body_model=schemas.VolumeUpdate, response_model=schemas.VolumeStatus, **storage),
        RouteSpec("POST", "/storage/cache/configure", configure_cache, body_model=schemas.CacheConfigure,
                  response_model=schemas.CacheStatus, **storage),
        RouteSpec("POST", "/storage/cache/clear", clear_cache, body_model=schemas.CacheClear,
                  response_model=schemas.CacheClearReceipt, **storage),
        RouteSpec("POST", "/storage/migrations/preflight", migration_preflight,
                  body_model=schemas.MigrationToPath | schemas.MigrationBetweenWorkspaces,
                  response_model=schemas.MigrationPreflight, **storage),
        RouteSpec("POST", "/storage/data-root/preflight", data_root_preflight, body_model=schemas.MigrationRootTarget,
                  response_model=schemas.RootPreflight, **storage),
        RouteSpec("POST", "/storage/data-root/move", data_root_move, 202,
                  body_model=schemas.MigrationRootTarget, response_model=schemas.StorageStatus,
                  requires_storage=False, caller="browser", **storage),
        RouteSpec("POST", "/storage/migrations", start_migration, 202,
                  body_model=schemas.MigrationStartToPath | schemas.MigrationStartFromPlan,
                  response_model=schemas.OperationId, **storage),
        RouteSpec("GET", "/storage/migrations/{id}", migration_status, path_model=IdPath,
                  response_model=schemas.OperationStatus, **storage),
        RouteSpec("POST", "/storage/migrations/{id}/cancel", cancel_migration, path_model=IdPath,
                  response_model=schemas.OperationStatus, **storage),
        RouteSpec("POST", "/storage/migrations/{id}/retry", retry_migration, 202, path_model=IdPath,
                  response_model=schemas.OperationStatus, **storage),
        RouteSpec("POST", "/storage/migrations/{id}/discard-target", discard_migration_target, path_model=IdPath,
                  body_model=schemas.DiscardMigration, response_model=schemas.DiscardReceipt, **storage),
    ]
