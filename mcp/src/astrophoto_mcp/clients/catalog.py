"""Translate names and tool DTOs to public catalog API requests."""

import ntpath
import posixpath
import math
import re
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastmcp.exceptions import ToolError
from pydantic import Field, MISSING, StrictInt, ValidationError, model_validator

from ..runtime.import_origins import prepare_operation
from ..runtime.continuation import page_with_cursor, prepare_query
from ..runtime.runlog import record_operation
from .contracts import CanonicalID, HTTPModel, Nonempty, OpaquePage
from .errors import (HostResponseError, HostTransportError, ImportOutcomeUnknown, ImportSchedulingError,
                     canonical_id, error_details, safe_fields)
from .transport import PREFIX, PublicHTTP

READ = {"readOnlyHint": True, "openWorldHint": False}
WRITE = {"destructiveHint": False, "openWorldHint": False}
DELETE = {"destructiveHint": True, "openWorldHint": False}
UNSET = MISSING


def resource(kind):
    return "image_result" if kind == "master_frame" else kind


def compact(**fields):
    return {name: value for name, value in fields.items() if value is not None}


def patch(**fields):
    return {name: value for name, value in fields.items() if value is not UNSET}


def capture_fields(capture):
    return capture.model_dump(exclude_unset=True) if capture else {}


def path_of(row):
    # Only the backend can resolve a workspace-relative key on the host.
    path = row.get("file_path")
    if path is None:
        return None
    if not isinstance(path, str) or not (posixpath.isabs(path) or ntpath.isabs(path)):
        raise ToolError("INVALID_RESPONSE: catalog file_path must be an absolute host path or null")
    return path


def subframe_path(row, collection_id):
    if (not isinstance(row, dict) or row.get("collection_id") != collection_id
            or not isinstance(row.get("file_name"), str) or not row["file_name"]
            or type(row.get("size_bytes")) is not int or row["size_bytes"] < 0
            or "file_path" not in row):
        raise ToolError("INVALID_RESPONSE: invalid subframe record")
    try:
        canonical_id(row.get("id"))
    except ToolError:
        raise ToolError("INVALID_RESPONSE: invalid subframe identifier") from None
    return path_of(row)


def validate_summary(row):
    if (not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]
            or not isinstance(row.get("name"), str) or not row["name"]
            or type(row.get("revision")) is not int or row["revision"] < 1
            or row.get("asset_type") not in ("subframe_collection", "video", "image_result", "master_frame")):
        raise ToolError("INVALID_RESPONSE: invalid catalog summary")
    try:
        canonical_id(row["id"])
    except ToolError:
        raise ToolError("INVALID_RESPONSE: invalid catalog summary identifier") from None
    if row["asset_type"] == "subframe_collection":
        if (type(row.get("count")) is not int or row["count"] < 0
                or row.get("frame_type") not in ("light", "dark", "flat", "bias", "dark_flat", "unknown")
                or row.get("calibration_state") not in ("calibrated", "uncalibrated", "unknown")):
            raise ToolError("INVALID_RESPONSE: invalid subframe collection summary")
    if row["asset_type"] == "master_frame" and row.get("master_type") not in (
            "light", "dark", "flat", "bias", "dark_flat", "unknown"):
        raise ToolError("INVALID_RESPONSE: invalid master frame summary")


def view(row):
    validate_summary(row)
    if (row.get("filter_state") not in ("selected", "none", "unknown")
            or "filter_id" not in row or "equipment_train_id" not in row
            or (row["filter_state"] == "selected") != (row["filter_id"] is not None)):
        raise ToolError("INVALID_RESPONSE: invalid optical binding")
    for field in ("filter_id", "equipment_train_id"):
        if row[field] is not None:
            try:
                canonical_id(row[field])
            except ToolError:
                raise ToolError("INVALID_RESPONSE: invalid optical binding identifier") from None
    for field in ("equipment_snapshot", "camera_snapshot", "filter_snapshot"):
        snapshot = row.get(field)
        if snapshot is not None and (not isinstance(snapshot, dict) or not isinstance(snapshot.get("name"), str)
                                     or not snapshot["name"]):
            raise ToolError("INVALID_RESPONSE: invalid equipment snapshot")
    equipment = row.get("equipment_snapshot")
    if equipment is not None:
        components = equipment.get("components")
        if (not isinstance(components, list) or any(not isinstance(item, dict)
                or not isinstance(item.get("name"), str) or not item["name"]
                or item.get("equipment_type") not in ("camera", "primary_optics", "optical_accessory", "filter", "other")
                for item in components)):
            raise ToolError("INVALID_RESPONSE: invalid equipment snapshot components")
    kind = row["asset_type"]
    capture = {name: row[name] for name in ("exposure_seconds", "iso", "gain", "offset", "binning",
                                            "readout_mode", "temperature_c") if name in row}
    for name, value in capture.items():
        if value is None:
            continue
        if name in ("binning", "readout_mode"):
            if not isinstance(value, str):
                raise ToolError("INVALID_RESPONSE: invalid capture parameter")
        elif type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
            raise ToolError("INVALID_RESPONSE: invalid capture parameter")
    camera_snapshot = row.get("camera_snapshot")
    if "camera_snapshot" in row:
        camera = camera_snapshot["name"] if camera_snapshot is not None else None
    else:
        camera = next((item["name"] for item in equipment["components"]
                       if item["equipment_type"] == "camera"), None) if equipment is not None else None
    result = compact(name=row["name"], reference=row["id"], notes=row.get("notes"),
                     frame_type=row.get("frame_type"), calibration_state=row.get("calibration_state"),
                     bias_calibration_state=row.get("bias_calibration_state"),
                     subframe_count=row.get("count"), master_type=row.get("master_type"),
                     created_at_utc=row.get("created_at_utc"), updated_at_utc=row.get("updated_at_utc"),
                     equipment_group=equipment["name"] if equipment is not None else None,
                     camera=camera,
                     filter_state=row.get("filter_state"), filter_name=(row.get("filter_snapshot") or {}).get("name"),
                     file_name=row.get("file_name"), file_path=path_of(row), workspace=row.get("workspace_id"))
    result["asset_type"] = kind
    if capture:
        result["capture"] = capture
    if row.get("source_collection_id"):
        result["source_collection"] = compact(name=row.get("source_collection_name"), reference=row["source_collection_id"])
    if snapshot := row.get("equipment_snapshot"):
        result["equipment_snapshot"] = {
            "name": snapshot["name"], "components": [
                {k: item.get(k) for k in ("name", "product_name", "equipment_type")}
                for item in snapshot["components"] if item["equipment_type"] != "filter"
            ],
        }
    if snapshot := row.get("filter_snapshot"):
        result["filter_snapshot"] = {k: snapshot.get(k) for k in ("name", "product_name")}
    if snapshot := row.get("camera_snapshot"):
        result["camera_snapshot"] = {k: snapshot.get(k) for k in ("name", "product_name")}
    return result


class CatalogClient:
    def __init__(self, api):
        self.api = api

    async def call(self, method, route, *, params=None, body=None, expected_instance=None, import_receipt=False):
        if import_receipt:
            operation_id = str(uuid4())
            await prepare_operation(operation_id, expected_instance)
            body = {**body, "operation_id": operation_id}
        return await self.api.catalog_request(method, route, params=params, body=body,
                                              **({'import_receipt': True} if import_receipt else {}),
                                              **({'expected_instance': expected_instance} if expected_instance else {}))

    async def page(self, route, params, cursor, limit, *, body=None, expected_instance=None):
        scope = [route, params, body]
        query = prepare_query(params, limit, cursor, scope)
        response = await self.api.catalog_request("POST" if body is not None else "GET", route,
                                                  params=query, body=body, page=True,
                                                  **({'expected_instance': expected_instance} if expected_instance else {}))
        return page_with_cursor(response, scope)

    async def update(self, route, row, changes, *, expected_instance=None):
        if not changes:
            raise ToolError("INVALID_ARGUMENT: provide at least one field to update")
        return await self.call("PATCH", route, body={"revision": row["revision"], **changes}, expected_instance=expected_instance)

    async def submit(self, sources, config, *, project=None, expected_instance=None):
        operation_id = str(uuid4())
        await prepare_operation(operation_id, expected_instance)
        result = await self.api.request("POST", "catalog-import", body={"sources": sources, "catalog": config,
                                                                      "operation_id": operation_id, **({"project": project} if project else {})},
                                        result="operation", expected_instance=expected_instance)
        return {"task": result["task"], "status": "queued"}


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


def catalog_error(response):
    code, details = error_details(response)
    status = response.status_code
    fields = safe_fields(details)
    if details.get("catalog_state") == "unconfirmed":
        fields["catalog_state"] = "unconfirmed"
        ids = details.get("deleted_files")
        if isinstance(ids, list):
            fields["deleted_files"] = repr([value for value in ids if _valid_id(value)])
    if isinstance(details.get("remaining_asset_ids"), list):
        if details.get("cleanup_pending") is True:
            fields["cleanup_pending"] = "true"
        for key in ("removed_asset_ids", "deleted_files", "remaining_asset_ids"):
            ids = details.get(key, [])
            if isinstance(ids, list):
                fields[key] = repr([value for value in ids if _valid_id(value)])
    if code == "IMPORT_SCHEDULING_FAILED":
        operation, task = details.get("operation_id"), details.get("task")
        if _valid_id(operation):
            fields["operation_id"] = operation
        if isinstance(task, str) and re.fullmatch(r"IMP-[A-F0-9]{8}", task):
            fields["task"] = task
    if code == "LIBRARY_RECORD_REFERENCED" and isinstance(details.get("references"), list):
        fields["references"] = repr([name for name in details["references"][:10] if isinstance(name, str)])
    if code == "REVISION_CONFLICT" and isinstance(details.get("existing_path"), str):
        fields["existing_path"] = repr(details["existing_path"])

    suffix = "".join(f" {key}={value}" for key, value in sorted(fields.items()))
    message = f"{code}: AstroPhoto HTTP {status}{suffix}"
    if (code == "IMPORT_SCHEDULING_FAILED" and "task" in fields and "operation_id" in fields
            and fields["task"] == "IMP-" + fields["operation_id"].replace("-", "")[:8].upper()):
        return ImportSchedulingError(message, fields["task"], fields["operation_id"])
    if fields.get("catalog_state") == "unconfirmed":
        message += "; files may already be deleted; query the original host before retrying"
    return HostResponseError(message, status, code=code, fields=fields)


def _valid_id(value):
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


Count = Annotated[StrictInt, Field(ge=0)]
Phase = Literal["queued", "preparing", "importing", "publishing", "completed", "failed", "cancelled"]
ImportState = Literal["queued", "running", "completed", "partial", "failed", "cancelled"]
ImportAsset = Literal["subframe_collection", "video", "image_result", "master_frame"]


class ErrorCode(HTTPModel):
    code: Nonempty


class ImportErrorEntry(ErrorCode):
    entry: Annotated[StrictInt, Field(ge=1)]


class ImportReceipt(HTTPModel):
    total: Count | MISSING = MISSING
    processed: Count | MISSING = MISSING
    copied: Count | MISSING = MISSING
    skipped: Count | MISSING = MISSING
    failed: Count | MISSING = MISSING
    errors: Annotated[list[ImportErrorEntry], Field(max_length=100)] | MISSING = MISSING
    binding_error: ErrorCode | None = None
    project_reference: CanonicalID | MISSING = MISSING
    project_error: ErrorCode | MISSING = MISSING
    catalog_id: CanonicalID | MISSING = MISSING
    catalog_name: Nonempty | MISSING = MISSING
    asset_type: ImportAsset | MISSING = MISSING

    @model_validator(mode="after")
    def validate_entry_and_asset_references(self):
        if self.errors is not MISSING:
            entries = {error.entry for error in self.errors}
            if len(entries) != len(self.errors) or (self.total is not MISSING and any(i > self.total for i in entries)):
                raise ValueError("invalid import error entries")
        fields = {"catalog_id", "catalog_name", "asset_type"}
        present = fields & self.model_fields_set
        if present and present != fields:
            raise ValueError("incomplete imported asset reference")
        return self


class ImportStatus(HTTPModel):
    operation_id: CanonicalID
    phase: Phase
    status: ImportState
    receipt: ImportReceipt
    error: ErrorCode | None = None

    @model_validator(mode="after")
    def completed_receipts_report_all_entries(self):
        receipt = self.receipt
        if self.phase == "completed":
            fields = {"total", "processed", "copied", "skipped", "failed", "errors"}
            if (not fields <= receipt.model_fields_set or receipt.processed != receipt.total
                    or receipt.copied + receipt.skipped + receipt.failed != receipt.processed
                    or len(receipt.errors) != min(receipt.failed, 100)):
                raise ValueError("inconsistent completed import receipt")
        return self


class CatalogHTTP(PublicHTTP):
    _http_error = staticmethod(catalog_error)
    async def _send(self, method, route, *, params=None, body=None, expected_instance=None, import_receipt=False):
        operation = body.get("operation_id") if import_receipt and body else None
        try:
            response = await self._response(method, PREFIX + route, params=params, body=body, expected_instance=expected_instance)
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

    async def request(self, method, route, *, body=None, result, expected_instance=None):
        status, payload = await self._send(method, "library/" + route, body=body, expected_instance=expected_instance,
                                           import_receipt=result == "operation")
        if result == "operation":
            return validate_import_receipt(status, payload, body.get("operation_id") if body else None)
        try:
            receipt = ImportStatus.model_validate(payload)
        except ValidationError:
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected import receipt") from None
        operation = receipt.operation_id
        task = "IMP-" + operation.replace("-", "")[:8].upper()
        if result != "operation_status" or status != 200 or route.rsplit("/", 1)[-1] not in (operation, task):
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned a different import receipt")
        record_operation(operation)
        return payload

    async def catalog_request(self, method, route, *, params=None, body=None, page=False, import_receipt=False, expected_instance=None):
        status, payload = await self._send(method, "catalog/" + route, params=params, body=body, expected_instance=expected_instance,
                                           import_receipt=import_receipt)
        if import_receipt:
            return validate_import_receipt(status, payload, body.get("operation_id") if body else None)
        if page:
            try:
                OpaquePage.model_validate(payload)
            except ValidationError:
                raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected catalog page") from None
        return payload
