"""HTTP operations for host paths and browser/agent import jobs."""

from ...api.contract import Empty, IdPath, RouteSpec
from . import schemas


def submit(storage, call):
    return {"operation_id": storage.imports.import_assets(call.body)}


def preview(storage, call):
    return storage.imports.preview(call.body)


def status(storage, call):
    return storage.operations.status(call.path.id, "import")


def cancel(storage, call):
    return storage.operations.cancel(call.path.id, "import")


def retry(storage, call):
    return storage.operations.retry(call.path.id, "import")


def asset_path(storage, call):
    return {"path": str(storage.assets.resolve_asset(call.path.id))}


def catalog_import(storage, call):
    return storage.imports.import_catalog(call.body.sources, call.body.catalog,
                                          project=call.body.model_dump(exclude_unset=True).get("project"),
                                          operation_id=call.body.model_dump(exclude_unset=True).get("operation_id"),
                                          origin="agent")


def catalog_status(storage, call):
    status = storage.imports.catalog_status(call.path.id)
    status.pop("compacted", None)
    return status


def retry_remaining(storage, call):
    return {"operation_id": storage.imports.retry_remaining(call.path.id)}


def routes():
    assets = {"group": "assets", "auth": "storage"}
    library = {"group": "library", "auth": "library"}
    return [
        RouteSpec("POST", "/assets/import", submit, 202, body_model=schemas.ImportSubmission,
                  response_model=schemas.OperationId, json_limit=512 * 1024, **assets),
        RouteSpec("POST", "/assets/import/preview", preview, quiet=True, body_model=schemas.ImportPreview,
                  response_model=schemas.PreviewResult, json_limit=512 * 1024, **assets),
        RouteSpec("GET", "/assets/imports/{id}", status, path_model=IdPath,
                  response_model=schemas.ImportStatus, **assets),
        RouteSpec("POST", "/assets/imports/{id}/cancel", cancel, business_result_logged=True, path_model=IdPath,
                  response_model=schemas.ImportStatus, **assets),
        RouteSpec("POST", "/assets/imports/{id}/retry", retry, 202, business_result_logged=True, path_model=IdPath,
                  response_model=schemas.ImportStatus, **assets),
        RouteSpec("GET", "/assets/{id}/path", asset_path, path_model=IdPath, response_model=schemas.AssetPath, **assets),
        RouteSpec("POST", "/library/catalog-import", catalog_import, 202, body_model=schemas.AgentCatalogImport,
                  response_model=schemas.CatalogTask, caller="agent", **library),
        RouteSpec("GET", "/library/catalog-import/{id}", catalog_status, path_model=schemas.TaskPath,
                  response_model=schemas.ImportStatus, caller="agent", **library),
        RouteSpec("POST", "/library/imports/{id}/retry-remaining", retry_remaining, 202, business_result_logged=True,
                  path_model=IdPath, body_model=Empty, response_model=schemas.OperationId, caller="browser", **library),
    ]
