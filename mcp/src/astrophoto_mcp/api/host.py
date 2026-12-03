"""HTTP access to the selected AstroPhoto extension and ComfyUI host."""

import re
from uuid import UUID

import httpx
from fastmcp.exceptions import ToolError

from ..config import HTTP_TIMEOUT
from ..target import INSTANCE_HEADER, ImportOutcomeUnknown, ImportSchedulingError, LocalTarget
from . import PREFIX, canonical_id, safe_fields


class HostResponseError(ToolError):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


class HostTransportError(ToolError):
    pass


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
    return payload


class HostHTTP:
    """Own target-bound transport for catalog, canvas and native host jobs."""
    def __init__(self, base_url, transport=None):
        self.base_url = base_url
        self.transport = transport

    def _http_error(self, response):
        code = "HTTP_ERROR"
        fields = {}
        try:
            payload = response.json()
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict):
                candidate = error.get("code")
                if isinstance(candidate, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", candidate):
                    code = candidate
                details = error.get("details")
                fields = safe_fields(details)
                if isinstance(details, dict) and details.get("catalog_state") == "unconfirmed":
                    fields["catalog_state"] = "unconfirmed"
                    deleted = details.get("deleted_files")
                    if isinstance(deleted, list):
                        valid = []
                        for item in deleted:
                            if isinstance(item, str):
                                try:
                                    if str(UUID(item)) == item:
                                        valid.append(item)
                                except ValueError:
                                    pass
                        fields["deleted_files"] = repr(valid)
                if isinstance(details, dict) and isinstance(details.get("remaining_asset_ids"), list):
                    if details.get("cleanup_pending") is True:
                        fields["cleanup_pending"] = "true"
                    for key in ("removed_asset_ids", "deleted_files", "remaining_asset_ids"):
                        ids = details.get(key, [])
                        if isinstance(ids, list):
                            fields[key] = repr([item for item in ids if isinstance(item, str)
                                                and re.fullmatch(r"[a-f0-9-]{36}", item)])
                if code == "IMPORT_SCHEDULING_FAILED" and isinstance(details, dict):
                    operation_id, task = details.get("operation_id"), details.get("task")
                    if isinstance(operation_id, str):
                        try:
                            if str(UUID(operation_id)) == operation_id:
                                fields["operation_id"] = operation_id
                        except ValueError:
                            pass
                    if isinstance(task, str) and re.fullmatch(r"IMP-[A-F0-9]{8}", task):
                        fields["task"] = task
                if code == "LIBRARY_RECORD_REFERENCED" and isinstance(details, dict):
                    refs = details.get("references")
                    if isinstance(refs, list):
                        fields["references"] = repr([name for name in refs[:10]
                                                     if isinstance(name, str)])
                if code == "REVISION_CONFLICT" and isinstance(details, dict):
                    path = details.get("existing_path")
                    if isinstance(path, str):
                        fields["existing_path"] = repr(path)
        except (ValueError, RecursionError):
            pass
        suffix = "".join(f" {key}={value}" for key, value in sorted(fields.items()))
        if (code == "IMPORT_SCHEDULING_FAILED" and "task" in fields and "operation_id" in fields
                and fields["task"] == "IMP-" + fields["operation_id"].replace("-", "")[:8].upper()):
            return ImportSchedulingError(f"{code}: AstroPhoto HTTP {response.status_code}{suffix}",
                                         fields["task"], fields["operation_id"])
        if fields.get("catalog_state") == "unconfirmed":
            return HostResponseError(f"{code}: AstroPhoto HTTP {response.status_code}{suffix}; "
                                     "files may already be deleted; query the original host before retrying", response.status_code)
        return HostResponseError(f"{code}: AstroPhoto HTTP {response.status_code}{suffix}", response.status_code)

    async def _response(self, method, path, *, params=None, body=None, missing_ok=False, expected_instance=None):
        headers = {"X-AstroPhoto-Agent": "1"}
        base_url = self.base_url
        if isinstance(base_url, LocalTarget):
            base_url, identity = base_url.binding()
            if expected_instance is not None and identity != expected_instance:
                raise ToolError("TARGET_INSTANCE_MISMATCH: selected AstroPhoto instance changed")
            headers[INSTANCE_HEADER] = identity
        elif expected_instance is not None:
            headers[INSTANCE_HEADER] = expected_instance
        async with httpx.AsyncClient(
            base_url=base_url, timeout=HTTP_TIMEOUT, transport=self.transport, trust_env=False,
            follow_redirects=False, headers=headers,
        ) as client:
            try:
                request = client.build_request(method, path, params=params, json=body)
            except (ValueError, TypeError, RecursionError):
                raise ToolError("INVALID_REQUEST: AstroPhoto requires serializable JSON fields") from None
            try:
                response = await client.send(request)
                if missing_ok and response.status_code == 404:
                    return response
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise self._http_error(exc.response) from None
            except httpx.TimeoutException:
                raise HostTransportError("TIMEOUT: AstroPhoto did not respond in time") from None
            except httpx.HTTPError:
                raise HostTransportError("NETWORK_ERROR: AstroPhoto could not be reached") from None
        return response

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
        operation = payload.get("operation_id")
        if result == "operation":
            return validate_import_receipt(status, payload, body.get("operation_id") if body else None)
        try:
            canonical_id(operation)
        except ToolError:
            raise ToolError("INVALID_RESPONSE: invalid import operation reference") from None
        expected_task = "IMP-" + operation.replace("-", "")[:8].upper()
        error = payload.get("error")
        if result == "operation_status" and error is not None and (
                not isinstance(error, dict) or not isinstance(error.get("code"), str) or not error["code"]):
            raise ToolError("INVALID_RESPONSE: invalid import error")
        if result == "operation_status" and isinstance(payload.get("receipt"), dict):
            receipt = payload["receipt"]
            counts = ("total", "processed", "copied", "skipped", "failed")
            if any(key in receipt and (type(receipt[key]) is not int or receipt[key] < 0) for key in counts):
                raise ToolError("INVALID_RESPONSE: invalid import counts")
            if "errors" in receipt:
                errors = receipt["errors"]
                if (not isinstance(errors, list) or len(errors) > 100
                        or any(not isinstance(item, dict) or type(item.get("entry")) is not int
                               or item["entry"] < 1 or ("total" in receipt and item["entry"] > receipt["total"])
                               or not isinstance(item.get("code"), str) or not item["code"] for item in errors)
                        or len({item["entry"] for item in errors}) != len(errors)):
                    raise ToolError("INVALID_RESPONSE: invalid import errors")
            if {"catalog_id", "catalog_name", "asset_type"} & receipt.keys():
                if (not isinstance(receipt.get("catalog_name"), str) or not receipt["catalog_name"]
                        or receipt.get("asset_type") not in ("subframe_collection", "video", "image_result", "master_frame")):
                    raise ToolError("INVALID_RESPONSE: invalid imported asset summary")
                try:
                    canonical_id(receipt.get("catalog_id"))
                except ToolError:
                    raise ToolError("INVALID_RESPONSE: invalid imported asset summary") from None
        if result == "operation_status" and payload.get("phase") == "completed":
            receipt = payload.get("receipt")
            counts = ("total", "processed", "copied", "skipped", "failed")
            if (not isinstance(receipt, dict)
                    or any(type(receipt.get(key)) is not int or receipt[key] < 0 for key in counts)
                    or receipt["processed"] != receipt["total"]
                    or sum(receipt[key] for key in counts[2:]) != receipt["processed"]):
                raise ToolError("INVALID_RESPONSE: invalid completed import counts")
            errors = receipt.get("errors")
            if not isinstance(errors, list) or len(errors) != min(receipt["failed"], 100):
                raise ToolError("INVALID_RESPONSE: invalid completed import errors")
        if (result == "operation_status" and status == 200 and (route.endswith("/" + operation) or route.endswith("/" + expected_task))
                and payload.get("phase") in ("queued", "preparing", "importing", "publishing", "completed", "failed", "cancelled")
                and isinstance(payload.get("receipt"), dict)):
            return payload
        raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected import receipt")

    async def catalog_request(self, method, route, *, params=None, body=None, page=False, import_receipt=False, expected_instance=None):
        status, payload = await self._send(method, "catalog/" + route, params=params, body=body, expected_instance=expected_instance,
                                           import_receipt=import_receipt)
        if import_receipt:
            return validate_import_receipt(status, payload, body.get("operation_id") if body else None)
        if page and (not isinstance(payload.get("items"), list) or "next" not in payload
                     or (payload["next"] is not None and
                         (not isinstance(payload["next"], str) or not payload["next"]))):
            raise ToolError("INVALID_RESPONSE: AstroPhoto returned an unexpected catalog page")
        return payload

    async def canvas_request(self, method, route, *, body=None, params=None):
        _, payload = await self._send(method, "canvas/" + route, body=body, params=params)
        return payload

    async def native_job(self, task_id, *, cancel=False):
        response = await self._response(
            "POST" if cancel else "GET", f"api/jobs/{task_id}" + ("/cancel" if cancel else ""),
            missing_ok=True,
        )
        if response.status_code == 404:
            return None
        try:
            payload = response.json()
        except (ValueError, RecursionError):
            raise ToolError("INVALID_RESPONSE: ComfyUI returned invalid job JSON") from None
        if not isinstance(payload, dict):
            raise ToolError("INVALID_RESPONSE: expected ComfyUI job data")
        if cancel:
            if type(payload.get("cancelled")) is not bool:
                raise ToolError("INVALID_RESPONSE: ComfyUI returned an invalid cancellation receipt")
        else:
            if payload.get("id") != str(task_id):
                raise ToolError("INVALID_RESPONSE: ComfyUI returned a different job")
            status = payload.get("status")
            if not isinstance(status, str) or status not in {"pending", "in_progress", "completed", "failed", "cancelled"}:
                raise ToolError("INVALID_RESPONSE: ComfyUI returned an invalid job status")
            if ((status in {"completed", "failed", "cancelled"} and "outputs" not in payload)
                    or ("outputs" in payload and not isinstance(payload["outputs"], dict))):
                raise ToolError("INVALID_RESPONSE: ComfyUI returned invalid job outputs")
        return payload

    async def native_artifact_available(self, reference):
        response = await self._response("HEAD", reference, missing_ok=True)
        return response.status_code != 404

    def instance_key(self):
        return self.base_url.binding() if isinstance(self.base_url, LocalTarget) else self.base_url
