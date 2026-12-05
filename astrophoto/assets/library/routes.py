"""HTTP registrations for files, import groups and formal result intake."""

from ...api.contract import IdPath, RouteSpec
from ..imports.schemas import CatalogTask
from . import batch, managed_delete, named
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


def batch_edit(service, call):
    return batch.edit(service, call.body)


def batch_impacts(service, call):
    return batch.impacts(service, call.body)


def batch_delete(service, call):
    return batch.delete(service, call.body)


def resolve(service, call):
    return batch.resolve(service, **call.body.model_dump())


def apply_preset(service, call):
    return batch.apply_preset(service, call.body)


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
        RouteSpec("POST", "/library/named/subframes", named_subframes, body_model=named.SubframesInput,
                  response_model=named.SubframesResult, **policy),
        RouteSpec("POST", "/library/named/append", named_append, 202, body_model=named.AppendInput,
                  response_model=CatalogTask, **policy),
        RouteSpec("POST", "/library/named/update", named_update, body_model=named.UpdateInput,
                  response_model=named.UpdateResult, **policy),
        RouteSpec("POST", "/library/named/deletion-impact", named_impact, body_model=named.Selection,
                  response_model=DeletionImpact, **policy),
        RouteSpec("POST", "/library/named/delete", named_delete, body_model=named.DeleteInput,
                  response_model=DeletionReceipt, **policy),
        RouteSpec("POST", "/library/resolve", resolve, body_model=batch.ResolveRequest,
                  response_model=batch.ResolveResult, **policy),
        RouteSpec("POST", "/library/batch-apply-preset", apply_preset, body_model=batch.ApplyPreset,
                  response_model=batch.BatchResult, **policy),
        RouteSpec("POST", "/library/batch-edit", batch_edit, body_model=batch.EditRequest,
                  response_model=batch.BatchResult, **policy),
        RouteSpec("POST", "/library/batch-deletion-impact", batch_impacts, body_model=batch.ImpactRequest,
                  response_model=batch.BatchResult, **policy),
        RouteSpec("POST", "/library/batch-delete", batch_delete, body_model=batch.DeleteBatch,
                  response_model=batch.BatchResult, **policy),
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
