"""HTTP registrations for files, import groups and formal result intake."""

from ...api.contract import IdPath, RouteSpec
from .. import managed_delete
from ..managed_schemas import DeleteRequest, DeletionImpact, DeletionReceipt
from .schemas import AssetListQuery, AssetPage, AssetRecord, CollectOutput, EditFile, GroupQuery, ImportGroupPage


def list_assets(service, call):
    return service.library.list_assets(call.query.search_parameters())


def asset_detail(service, call):
    return service.library.get_asset(call.path.id)


def list_groups(service, call):
    return service.library.list_import_groups(call.query.model_dump(exclude_unset=True))


def collect_output(service, call):
    return service.library.collect_output(call.body.output_id, call.body.attributes.model_dump(exclude_unset=True))


def update_asset(service, call):
    return service.library.update_asset(call.path.id, call.body.attributes.model_dump(exclude_unset=True))


def deletion_impact(service, call):
    return managed_delete.deletion_impact(service, "asset_lookup", call.path.id)


def remove_file(service, call):
    return managed_delete.remove_file(service, "asset_lookup", call.path.id, None,
                                      call.body.model_dump(exclude_unset=True))


def routes():
    base = "/library/assets"
    detail = base + "/{id}"
    policy = {"group": "library", "auth": "library"}
    return [
        RouteSpec("GET", base, list_assets, query_model=AssetListQuery, response_model=AssetPage, **policy),
        RouteSpec("GET", detail, asset_detail, path_model=IdPath, response_model=AssetRecord, **policy),
        RouteSpec("GET", "/library/import-groups", list_groups, query_model=GroupQuery,
                  response_model=ImportGroupPage, **policy),
        RouteSpec("POST", base, collect_output, 201, body_model=CollectOutput, response_model=AssetRecord, **policy),
        RouteSpec("PATCH", detail, update_asset, path_model=IdPath, body_model=EditFile,
                  response_model=AssetRecord, **policy),
        RouteSpec("GET", detail + "/deletion-impact", deletion_impact, path_model=IdPath,
                  response_model=DeletionImpact, **policy),
        RouteSpec("DELETE", detail, remove_file, path_model=IdPath, body_model=DeleteRequest,
                  response_model=DeletionReceipt, **policy),
    ]
