"""HTTP registrations for files, import groups and formal result intake."""

from ...api.contract import IdPath, RouteSpec
from ..imports.schemas import CatalogTask
from . import managed_delete, resolution, named
from .managed_schemas import DeleteRequest, DeletionImpact, DeletionReceipt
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


def resolve(service, call):
    return resolution.resolve(service, **call.body.model_dump())


def named_subframes(service, call):
    return named.subframes(service, call.body)


def named_append(service, call):
    return named.append(service, call.body)


def named_update(service, call):
    return named.update(service, call.body)


def named_impact(service, call):
    return named.impact(service, call.body)


def named_delete(service, call):
    return named.delete(service, call.body)


def routes():
    base = "/library/assets"
    detail = base + "/{id}"
    policy = {"group": "library", "auth": "library"}
    return [
        RouteSpec("POST", "/library/named/subframes", named_subframes, quiet=True, body_model=named.SubframesInput,
                  response_model=named.SubframesResult, **policy),
        RouteSpec("POST", "/library/named/append", named_append, 202, body_model=named.AppendInput,
                  response_model=CatalogTask, **policy),
        RouteSpec("POST", "/library/named/update", named_update, business_result_logged=True, body_model=named.UpdateInput,
                  response_model=named.UpdateResult, **policy),
        RouteSpec("POST", "/library/named/deletion-impact", named_impact, quiet=True, body_model=named.Selection,
                  response_model=DeletionImpact, **policy),
        RouteSpec("POST", "/library/named/delete", named_delete, business_result_logged=True, body_model=named.DeleteInput,
                  response_model=DeletionReceipt, **policy),
        RouteSpec("POST", "/library/resolve", resolve, quiet=True, body_model=resolution.ResolveRequest,
                  response_model=resolution.ResolveResult, **policy),
        RouteSpec("GET", base, list_assets, query_model=AssetListQuery, response_model=AssetPage, **policy),
        RouteSpec("GET", detail, asset_detail, path_model=IdPath, response_model=AssetRecord, **policy),
        RouteSpec("GET", "/library/import-groups", list_groups, query_model=GroupQuery,
                  response_model=ImportGroupPage, **policy),
        RouteSpec("POST", base, collect_output, 201, business_result_logged=True, body_model=CollectOutput, response_model=AssetRecord, **policy),
        RouteSpec("PATCH", detail, update_asset, business_result_logged=True, path_model=IdPath, body_model=EditFile,
                  response_model=AssetRecord, **policy),
        RouteSpec("GET", detail + "/deletion-impact", deletion_impact, path_model=IdPath,
                  response_model=DeletionImpact, **policy),
        RouteSpec("DELETE", detail, remove_file, business_result_logged=True, path_model=IdPath, body_model=DeleteRequest,
                  response_model=DeletionReceipt, **policy),
    ]
