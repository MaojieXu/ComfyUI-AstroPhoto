"""Import submission, subframe append and task status shared by the HTTP routes and the MCP tools."""

from pydantic import ValidationError

from ...assets.imports import schemas as import_schemas
from ...assets.library import named
from ...core.errors import FailureEvidence, StorageError, WriteUnconfirmed


class _CatalogStatus(import_schemas.ImportStatus):
    """Keep the service's verified retention state inside the host boundary."""

    compacted: bool = False


class ImportCalls:
    """Submit and read this host's import tasks through its live services."""

    def __init__(self, services):
        self.services = services

    async def submit(self, instance_id, operation_id, sources, catalog, project):
        """Submit one catalog import once and return the task its storage registered."""
        call = _body(import_schemas.AgentCatalogImport, {
            "sources": sources, "catalog": catalog, "operation_id": operation_id,
            **({"project": project} if project is not None else {})})
        values = call.model_dump(exclude_unset=True)
        return await self._submit(instance_id, operation_id, lambda storage: storage.imports.import_catalog(
            call.sources, call.catalog, project=values.get("project"), operation_id=operation_id, origin="agent"))

    async def append(self, instance_id, operation_id, collection_name, sources):
        """Append files to one named collection once and return the task its storage registered."""
        call = _body(named.AppendInput, {"name": collection_name, "sources": sources, "operation_id": operation_id})
        return await self._submit(instance_id, operation_id, lambda storage: storage.imports.append_named_subframes(
            call.name, call.sources, operation_id=operation_id, origin="agent"))

    async def status(self, source_instance_id, operation_id):
        """Read one import task of the storage the credential names, refusing every other instance."""
        return await self.services._invoke(
            source_instance_id, lambda storage: storage.imports.catalog_status(operation_id),
            response_model=_CatalogStatus)

    async def _submit(self, instance_id, operation_id, work):
        """Report a submission that may have been accepted as unknown instead of rejected."""
        try:
            return await self.services._invoke(instance_id, work, response_model=import_schemas.CatalogTask)
        except WriteUnconfirmed as exc:
            if _not_scheduled(exc, operation_id):
                raise
            try:
                await self.services._invoke(
                    instance_id, lambda storage: storage.operations.get(operation_id, "import"),
                    response_model=None)
            except Exception as probe_error:
                # Only an authoritative miss in the original library disproves registration.
                if isinstance(probe_error, StorageError) and probe_error.code == "OPERATION_NOT_FOUND":
                    raise StorageError(exc.code, str(exc), details=exc.details,
                                       diagnostic=exc.diagnostic
                                       or FailureEvidence("commit_import", "commit_not_applied")) from exc
                raise WriteUnconfirmed("IMPORT_OUTCOME_UNKNOWN", details={"operation_id": operation_id},
                                       diagnostic=FailureEvidence("read_task_receipt", "read_failed")) from probe_error
            raise WriteUnconfirmed("IMPORT_OUTCOME_UNKNOWN", details={"operation_id": operation_id},
                                   diagnostic=FailureEvidence("validate_receipt",
                                                              "operation_receipt_missing")) from exc


def _not_scheduled(exc, operation_id):
    """Report whether the storage registered the operation and then failed to schedule it."""
    details = exc.details if isinstance(exc.details, dict) else {}
    return exc.code == "IMPORT_SCHEDULING_FAILED" and details.get("operation_id") == operation_id


def _body(model, values):
    try:
        return model.model_validate(values)
    except ValidationError as exc:
        error = exc.errors(include_url=False, include_input=False)[0]
        details = {"location": "body", "validation_type": error["type"]}
        field = error["loc"][0] if error["loc"] else None
        if isinstance(field, str) and field in model.model_fields:
            details["field"] = field
        raise StorageError("INVALID_REQUEST", details=details,
                           diagnostic=FailureEvidence("validate_input", "validate_input")) from None
