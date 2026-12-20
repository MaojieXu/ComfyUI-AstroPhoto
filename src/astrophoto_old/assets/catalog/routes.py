"""aiohttp contracts for classified resources, subframes and master bindings."""

from functools import partial

from ...api.contract import IdPath, RouteSpec
from ..library import managed_delete
from ..imports.schemas import CatalogImportSources, CatalogTask
from ..library.managed_schemas import DeleteRequest, DeletionImpact, DeletionReceipt
from . import schemas, service


def listing(runtime, call):
    return service.list_resources(runtime, call.path.resource, call.query.model_dump(exclude_unset=True))


def import_calibration_candidates(runtime, call):
    return service.import_calibration_candidates(runtime, call.body.model_dump(exclude_unset=True),
                                                 call.query.model_dump(exclude_unset=True))


def detail(runtime, call):
    return service.get_resource(runtime, call.path.resource, call.path.id,
                                detail=call.query.summary != "1", bindings=call.query.bindings == "1")


def preview_edit(runtime, call):
    return service.preview_edit(runtime, call.path.resource, call.path.id, call.body.model_dump(exclude_unset=True))


def edit(runtime, call):
    return service.edit_resource(runtime, call.path.resource, call.path.id, call.body.model_dump(exclude_unset=True))


def inspect_folder(runtime, call):
    return service.inspect_folder(runtime, call.body.path, limit=call.query.limit, after=call.query.after)


def collection_files(runtime, call):
    return service.list_members(runtime, call.path.id, limit=call.query.limit, after=call.query.after,
                                asset_view=call.query.view == "assets")


def collection_file(runtime, call):
    return service.get_member(runtime, call.path.id, call.path.file_id)


def append_subframes(runtime, call):
    return runtime.imports.append_subframes(call.path.id, call.body.sources,
                                            operation_id=call.body.model_dump(exclude_unset=True).get("operation_id"))


def assignments(runtime, call):
    return service.assign(runtime, call.path.id, call.body.master_ids, preview=call.body.preview,
                          confirmation_token=call.body.confirmation_token)


def named_binding(runtime, call):
    return service.named_binding(runtime, call.body.collection_name, call.body.master_names,
                                 preview=call.body.preview, confirmation_token=call.body.confirmation_token)


def batch_bindings(runtime, call):
    return service.batch_bindings(runtime, call.body.collection_ids, call.body.master_id,
                                  call.body.action, preview=call.body.preview, confirmation_tokens=call.body.confirmation_tokens,
                                  collection_names=call.body.collection_names, master_name=call.body.master_name)


def linked_masters(runtime, call):
    return service.list_masters(runtime, call.path.id)


def unlink(runtime, call):
    return service.unbind(runtime, call.path.id, call.path.master_id)


def resource_impact(runtime, call):
    return managed_delete.deletion_impact(runtime, call.path.resource, call.path.id)


def member_impact(runtime, call):
    return managed_delete.deletion_impact(runtime, "subframe_collection", call.path.id, call.path.file_id)


def remove_collection(runtime, call):
    return managed_delete.remove_collection(runtime, call.path.id, call.body.model_dump(exclude_unset=True))


def remove_file(runtime, call):
    return managed_delete.remove_file(runtime, call.path.resource, call.path.id, None, call.body.model_dump(exclude_unset=True))


def remove_member(runtime, call):
    return managed_delete.remove_file(runtime, "subframe_collection", call.path.id, call.path.file_id,
                                      call.body.model_dump(exclude_unset=True))


def routes():
    route = partial(RouteSpec, group="catalog", auth="library")
    members = "/catalog/subframe_collection/{id}/files"
    bindings = "/catalog/subframe_collection/{id}/bindings"
    resource = "/catalog/{resource}/{id}"
    return [
        route("POST", "/catalog/source-folder", inspect_folder, quiet=True, query_model=schemas.DirectoryQuery,
              body_model=schemas.DirectoryRequest, response_model=schemas.NamedFiles | schemas.FileNamePage),
        route("GET", members, collection_files, path_model=IdPath, query_model=schemas.MembersQuery, response_model=schemas.MemberPage),
        route("GET", members + "/{file_id}", collection_file, path_model=schemas.MemberPath, response_model=schemas.SubframeFile),
        route("GET", members + "/{file_id}/deletion-impact", member_impact, path_model=schemas.MemberPath, response_model=DeletionImpact),
        route("POST", members, append_subframes, 202, path_model=IdPath, body_model=CatalogImportSources, response_model=CatalogTask),
        route("DELETE", members + "/{file_id}", remove_member, business_result_logged=True, path_model=schemas.MemberPath, body_model=DeleteRequest, response_model=DeletionReceipt),
        route("POST", "/catalog/calibration-candidates", import_calibration_candidates, quiet=True,
              query_model=schemas.CandidateQuery, body_model=schemas.CalibrationCandidates, response_model=schemas.CatalogPage),
        route("POST", "/catalog/calibration-bindings/named", named_binding, body_model=schemas.NamedBinding, response_model=schemas.Comparisons),
        route("POST", "/catalog/calibration-bindings/batch", batch_bindings, body_model=schemas.BatchBinding, response_model=schemas.BatchBindingResult),
        route("POST", bindings, assignments, path_model=IdPath, body_model=schemas.BindMasters, response_model=schemas.Comparisons),
        route("GET", bindings, linked_masters, path_model=IdPath, response_model=schemas.MasterList),
        route("DELETE", bindings + "/{master_id}", unlink, path_model=schemas.BindingPath, response_model=schemas.Unlinked),
        route("DELETE", "/catalog/subframe_collection/{id}", remove_collection, business_result_logged=True, path_model=IdPath, body_model=DeleteRequest, response_model=DeletionReceipt),
        route("GET", resource + "/deletion-impact", resource_impact, path_model=schemas.ResourcePath, response_model=DeletionImpact),
        route("GET", "/catalog/{resource}", listing, path_model=schemas.ListingPath, query_model=schemas.CatalogQuery, response_model=schemas.CatalogPage),
        route("GET", resource, detail, path_model=schemas.ResourcePath, query_model=schemas.DetailQuery, response_model=schemas.CatalogResource),
        route("POST", resource + "/edit-preview", preview_edit, path_model=schemas.ResourcePath,
              body_model=schemas.ResourcePatch, response_model=schemas.EditImpact),
        route("PATCH", resource, edit, business_result_logged=True, path_model=schemas.ResourcePath, body_model=schemas.ResourcePatch, response_model=schemas.CatalogResource),
        route("DELETE", resource, remove_file, business_result_logged=True, path_model=schemas.ResourcePath, body_model=DeleteRequest, response_model=DeletionReceipt),
    ]
