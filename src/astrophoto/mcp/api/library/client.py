"""Library API transport and the name-based catalog client."""

from uuid import uuid4

from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from ...runtime.runlog import record_operation
from ..errors import HostTransportError, ImportOutcomeUnknown, canonical_id
from ..http import PREFIX, PublicAPI
from .errors import catalog_error
from .models import ImportStatus


def validate_import_receipt(status, payload, expected_operation=None):
    operation = payload.get("operation_id")
    if expected_operation is not None and (operation != expected_operation or status != 202
            or payload.get("task") != "IMP-" + expected_operation.replace("-", "")[:8].upper()):
        raise ImportOutcomeUnknown(expected_operation)
    try:
        canonical_id(operation)
    except ToolError:
        raise ToolError("IMPORT_RECEIPT_INVALID: submission may have been accepted; query the original host before retrying") from None
    task = payload.get("task")
    if status != 202 or task != "IMP-" + operation.replace("-", "")[:8].upper():
        raise ToolError(f"IMPORT_RECEIPT_INVALID: submission may have been accepted; "
                        f"query the original host using operation_id={operation} before retrying")
    record_operation(operation)
    return payload


class LibraryAPI(PublicAPI):
    _http_error = staticmethod(catalog_error)

    async def _send(self, method, route, *, body=None, expected_instance=None, import_receipt=False):
        operation = body.get("operation_id") if import_receipt and body else None
        try:
            response = await self._response(method, PREFIX + route, body=body,
                                            expected_instance=expected_instance)
        except HostTransportError as exc:
            if operation is not None:
                raise ImportOutcomeUnknown(operation) from exc
            raise
        try:
            payload = response.json()
        except (ValueError, RecursionError):
            if import_receipt and response.status_code == 202:
                if operation is not None:
                    raise ImportOutcomeUnknown(operation) from None
                raise ToolError("IMPORT_RECEIPT_INVALID: submission may have been accepted; query the original host before retrying") from None
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned invalid JSON") from None
        if not isinstance(payload, dict):
            if import_receipt and response.status_code == 202:
                if operation is not None:
                    raise ImportOutcomeUnknown(operation)
                raise ToolError("IMPORT_RECEIPT_INVALID: submission may have been accepted; query the original host before retrying")
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected host response")
        return response.status_code, payload

    async def library_request(self, method, route, *, body=None, expected_instance=None, import_receipt=False):
        return await self._send(method, 'library/' + route, body=body,
                                expected_instance=expected_instance, import_receipt=import_receipt)

    async def import_request(self, method, route, *, body=None, result, expected_instance=None):
        status, payload = await self.library_request(method, route, body=body, expected_instance=expected_instance,
                                                     import_receipt=result == 'operation')
        if result == 'operation':
            return validate_import_receipt(status, payload, body.get('operation_id') if body else None)
        try:
            receipt = ImportStatus.model_validate(payload)
        except ValidationError:
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected import receipt") from None
        operation = receipt.operation_id
        task = "IMP-" + operation.replace("-", "")[:8].upper()
        if result != 'operation_status' or status != 200 or route.rsplit("/", 1)[-1] not in (operation, task):
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned a different import receipt")
        record_operation(operation)
        return payload


class LibraryClient:
    def __init__(self, api):
        self.api = api

    async def submit(self, sources, config, *, project=None, expected_instance=None, origins=None):
        operation_id = str(uuid4())
        if origins is not None:
            await origins.record(operation_id, expected_instance)
        result = await self.api.import_request('POST', 'catalog-import',
                                               body={"sources": sources, "catalog": config,
                                                     "operation_id": operation_id,
                                                     **({"project": project} if project else {})},
                                               result="operation", expected_instance=expected_instance)
        return {"task": result["task"], "status": "queued"}
