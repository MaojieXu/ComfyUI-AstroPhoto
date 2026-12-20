"""Catalog, subframe and calibration calls shared by the HTTP routes and the MCP tools."""

from pydantic import ValidationError

from ...assets.catalog import schemas as catalog_schemas
from ...assets.catalog import service as catalog_service
from ...assets.library import named, resolution
from ...assets.library.managed_schemas import DeletionImpact, DeletionReceipt
from ...core.errors import FailureEvidence, StorageError


class LibraryCalls:
    """Read and write catalog records through this host's live services."""

    def __init__(self, services):
        self.services = services

    async def list_assets(self, filters):
        """Return one page of library assets."""
        return await self.services._invoke(
            lambda storage: catalog_service.list_resources(
                storage, "assets", _fields(catalog_schemas.CatalogQuery, filters, "query")),
            response_model=catalog_schemas.CatalogPage)

    async def resolve(self, request):
        """Return one asset by its unique name."""
        return await self.services._invoke(
            lambda storage: _resolve(storage, request),
            response_model=resolution.ResolveResult)

    async def preview_update(self, request):
        """Inspect link losses while resolving the named target."""
        return await self.services._invoke(
            lambda storage: named.preview_update(storage, _body(named.UpdateInput, request)),
            response_model=catalog_schemas.EditImpact)

    async def update_asset(self, request):
        """Update explicitly supplied fields of one named asset."""
        return await self.services._invoke(
            lambda storage: named.update(storage, _body(named.UpdateInput, request)),
            response_model=named.UpdateResult)

    async def list_subframes(self, request):
        """Return one page of the files registered in one collection."""
        return await self.services._invoke(
            lambda storage: named.subframes(storage, _body(named.SubframesInput, request)),
            response_model=named.SubframesResult)

    async def inspect_folder(self, request, query):
        """List the files of one host folder without reading their metadata."""
        return await self.services._invoke(
            lambda storage: _inspect(storage, request, query),
            response_model=catalog_schemas.NamedFiles | catalog_schemas.FileNamePage)

    async def calibration_candidates(self, filters):
        """Return one page of calibration masters that may match a collection."""
        return await self.services._invoke(
            lambda storage: catalog_service.list_resources(
                storage, "calibration_master", _fields(catalog_schemas.CatalogQuery, filters, "query")),
            response_model=catalog_schemas.CatalogPage)

    async def import_candidates(self, body, query):
        """Return one page of calibration candidates for an import."""
        return await self.services._invoke(
            lambda storage: catalog_service.import_calibration_candidates(
                storage, _fields(catalog_schemas.CalibrationCandidates, body),
                _fields(catalog_schemas.CandidateQuery, query, "query")),
            response_model=catalog_schemas.CatalogPage)

    async def bind_calibration_by_name(self, body):
        """Preview or submit calibration masters named for one collection."""
        return await self.services._invoke(
            lambda storage: _named_binding(storage, body),
            response_model=catalog_schemas.Comparisons)

    async def batch_calibration(self, body):
        """Preview or submit one calibration action for several collections."""
        return await self.services._invoke(
            lambda storage: _batch(storage, body),
            response_model=catalog_schemas.BatchBindingResult)

    async def deletion_impact(self, request):
        """Describe the current deletion impact of one named target."""
        return await self.services._invoke(
            lambda storage: named.impact(storage, _body(named.Selection, request)),
            response_model=DeletionImpact)

    async def delete_named(self, request):
        """Delete one named target after the impact its receipt describes."""
        return await self.services._invoke(
            lambda storage: named.delete(storage, _body(named.DeleteInput, request)),
            response_model=DeletionReceipt)


def _body(model, values, location="body"):
    try:
        return model.model_validate(values)
    except ValidationError as exc:
        raise _invalid(exc, model, location) from None


def _fields(model, values, location="body"):
    return _body(model, values, location).model_dump(exclude_unset=True)


def _invalid(exc, model, location):
    error = exc.errors(include_url=False, include_input=False)[0]
    details = {"location": location, "validation_type": error["type"]}
    field = error["loc"][0] if error["loc"] else None
    if isinstance(field, str) and field in model.model_fields:
        details["field"] = field
    return StorageError("INVALID_REQUEST", details=details,
                        diagnostic=FailureEvidence("validate_input", "validate_input"))


def _resolve(storage, request):
    return resolution.resolve(storage, **_fields(resolution.ResolveRequest, request))


def _inspect(storage, request, query):
    body = _body(catalog_schemas.DirectoryRequest, request)
    page = _body(catalog_schemas.DirectoryQuery, query, "query")
    return catalog_service.inspect_folder(storage, body.path, limit=page.limit, after=page.after)


def _named_binding(storage, body):
    call = _body(catalog_schemas.NamedBinding, body)
    return catalog_service.named_binding(storage, call.collection_name, call.master_names,
                                         preview=call.preview, confirmation_token=call.confirmation_token)


def _batch(storage, body):
    call = _body(catalog_schemas.BatchBinding, body)
    return catalog_service.batch_bindings(storage, call.collection_ids, call.master_id, call.action,
                                          preview=call.preview, confirmation_tokens=call.confirmation_tokens,
                                          collection_names=call.collection_names, master_name=call.master_name)
