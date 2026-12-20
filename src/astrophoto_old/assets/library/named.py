"""Complete name-based catalog use cases at the business boundary."""

from pydantic import Field, JsonValue, ValidationError, model_validator

from ...api.contract import CanonicalId, InputModel, OutputModel
from ...core.errors import StorageError
from ..catalog import edits, queries as catalog_queries
from ..catalog import schemas as catalog_schemas
from ..catalog import service as catalog_service
from ..imports.schemas import CatalogImportSources
from ..pagination import PageLimit
from . import managed_delete, resolution
from .managed_rename import catalog_edit


class NameInput(InputModel):
    name: catalog_schemas.Name


class SubframesInput(NameInput):
    limit: PageLimit = 50
    after: CanonicalId | None = None
    expected_collection_id: CanonicalId | None = None


class SubframesResult(catalog_schemas.MemberPage):
    collection_id: CanonicalId


class AppendInput(CatalogImportSources, NameInput):
    pass


class UpdateInput(NameInput):
    confirmation_token: str | None = None
    patch: dict[str, JsonValue] = Field(min_length=1)
    expected_id: CanonicalId | None = None


class UpdateResult(OutputModel):
    detach: list[catalog_schemas.EditLink] = Field(default_factory=list)
    attach: list[catalog_schemas.EditLink] = Field(default_factory=list)
    resource: catalog_schemas.CatalogResource
    updated_fields: list[str]
    cleared_fields: list[str]


class Selection(NameInput):
    file_name: str | None = None
    file_path: str | None = None
    expected_id: CanonicalId | None = None
    expected_member_id: CanonicalId | None = None

    @model_validator(mode="after")
    def one_file_selector(self):
        if self.file_name is not None and self.file_path is not None:
            raise ValueError("Choose one file selector")
        return self


class DeleteInput(Selection):
    impact_revision: str | None = None


def subframes(runtime, request):
    with runtime.db.session(transaction="read") as session:
        group = catalog_queries.collection_by_name(session, request.name)
        if request.expected_collection_id is not None and request.expected_collection_id != group.id:
            raise StorageError("REVISION_CONFLICT")
        return {**catalog_queries.list_members(session, group.id, request.limit, request.after), "collection_id": group.id}


def append(runtime, request):
    return runtime.imports.append_named_subframes(request.name, request.sources,
                                                   operation_id=request.model_dump(exclude_unset=True).get("operation_id"))


def _resolve_edit(session, request):
    found = resolution.resolve_in_session(session, request.name)
    kind, ident = found["kind"], found["resource"]["id"]
    if request.expected_id is not None and request.expected_id != ident:
        raise StorageError("REVISION_CONFLICT")
    if "confirmation_token" in request.patch:
        raise StorageError("INVALID_REQUEST")
    try:
        patch = catalog_schemas.PATCH_MODELS[kind].model_validate(request.patch).model_dump(exclude_unset=True)
    except ValidationError as exc:
        raise StorageError("INVALID_REQUEST") from exc
    return kind, ident, patch


def preview_update(runtime, request):
    """Preview the current name resolution and calibration changes together."""
    with runtime.db.session(transaction="read") as session:
        return edits.prepare(session, *_resolve_edit(session, request)).impact


def update(runtime, request):
    with catalog_edit(runtime, "name" in request.patch) as (session, rename):
        kind, ident, patch = _resolve_edit(session, request)
        receipt = {}
        payload = {**patch, "confirmation_token": request.confirmation_token}
        result = catalog_service.update_resource(session, kind, ident, payload, rename, receipt=receipt)
        return {**receipt, "resource": result, "updated_fields": list(patch),
                "cleared_fields": [key for key, value in patch.items() if value is None]}


def impact(runtime, request):
    return managed_delete.deletion_impact(runtime, None, None, selector=request)


def delete(runtime, request):
    with runtime.db.session(transaction="read") as session:
        kind, ident, member = managed_delete.named_target(session, request)
    body = {"impact_revision": request.impact_revision}
    if kind == "subframe_collection" and member is None:
        return managed_delete.remove_collection(runtime, ident, body, selector=request)
    return managed_delete.remove_file(runtime, kind, ident, member, body, selector=request)
