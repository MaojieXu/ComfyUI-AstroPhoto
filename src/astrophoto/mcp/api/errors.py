"""Safe errors from AstroPhoto HTTP requests and mutation receipts."""

import re
from uuid import UUID

from fastmcp.exceptions import ToolError

from ...core.error_catalog import spec_for


def canonical_id(value):
    try:
        if isinstance(value, str) and len(value) == 36 and str(UUID(value)) == value:
            return value
    except ValueError:
        pass
    raise ToolError("INVALID_REQUEST: expected a canonical UUID")


def safe_fields(details):
    """Return the bounded field/reason map of a validation error without leaking secrets."""
    fields = details.get("fields") if isinstance(details, dict) else None
    if not isinstance(fields, dict):
        return {}
    result = {}
    for key, value in list(fields.items())[:12]:
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        if not 0 < len(key) <= 40 or not 0 < len(value) <= 40:
            continue
        if not all(character.isalnum() or character in "_.-" for character in key + value):
            continue
        result[key] = value
    return result


class HostResponseError(ToolError):
    def __init__(self, message, status, *, code=None, fields=None, request_id=None, evidence=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.fields = fields or {}
        self.request_id = request_id
        self.evidence = evidence or {}


class HostTransportError(ToolError):
    pass


class ImportTaskError(ToolError):
    def __init__(self, message, task, operation_id):
        super().__init__(message)
        self.task = task
        self.operation_id = operation_id


class ImportSchedulingError(ImportTaskError):
    pass


class ImportOutcomeUnknown(ImportTaskError):
    def __init__(self, operation_id):
        super().__init__(f"IMPORT_OUTCOME_UNKNOWN: call library_import_status(task={operation_id}) before retrying",
                         operation_id, operation_id)


def write_result_unconfirmed(error):
    """Whether a failed write may still have been applied on the original host."""
    if isinstance(error, HostResponseError):
        return error.status >= 500
    return str(error).startswith(("NETWORK_ERROR:", "TIMEOUT:", "INVALID_RESPONSE:"))


def direct_write_unconfirmed(error):
    """Whether a failed direct write may still have been applied on the bound host."""
    if error.code in {"EQUIPMENT_VERSION_CONFLICT", "STORAGE_NOT_OPEN"}:
        return False
    # An unregistered code falls back to the catalog's input category, so this stays conservative.
    return spec_for(error.code).category not in {"input", "not_found", "denied", "conflict", "busy"}


def error_details(response):
    try:
        payload = response.json()
    except (ValueError, RecursionError):
        payload = None
    error = payload.get("error") if isinstance(payload, dict) else None
    headers = getattr(response, "headers", {})
    error = error if isinstance(error, dict) else {}
    candidate = headers.get("X-AstroPhoto-Error-Code") or error.get("code")
    details = error.get("details")
    code = candidate if isinstance(candidate, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", candidate) else "HTTP_ERROR"
    return code, details if isinstance(details, dict) else {}


_EVIDENCE = re.compile(r"[a-z][a-z0-9_]{0,63}")


def error_evidence(response):
    """Return the safe stage and reason the host published with a failure."""
    try:
        payload = response.json()
    except (ValueError, RecursionError):
        payload = None
    error = payload.get("error") if isinstance(payload, dict) else None
    headers = getattr(response, "headers", {})
    error = error if isinstance(error, dict) else {}
    values = {"stage": error.get("stage") or headers.get("X-AstroPhoto-Failure-Stage"),
              "reason_code": error.get("reason_code") or headers.get("X-AstroPhoto-Failure-Reason")}
    return {key: value for key, value in values.items() if isinstance(value, str) and _EVIDENCE.fullmatch(value)}


def error_request_id(response):
    """Return the request ID the host published for this failure."""
    request_id = response.headers.get("X-Request-ID")
    try:
        payload = response.json()
    except (ValueError, RecursionError):
        payload = None
    body_request = payload.get("request_id") if isinstance(payload, dict) else None
    pattern = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    return next((value for value in (request_id, body_request) if isinstance(value, str) and
                 re.fullmatch(pattern, value)), None)


def http_error(response):
    code, details = error_details(response)
    fields = safe_fields(details)
    if code == "REVISION_CONFLICT" and isinstance(details.get("existing_path"), str):
        fields["existing_path"] = repr(details["existing_path"])
    request_id = error_request_id(response)
    evidence = error_evidence(response)
    suffix = "".join(f" {key}={value}" for key, value in sorted(fields.items()))
    suffix += "".join(f" {key}={value}" for key, value in evidence.items())
    if request_id:
        suffix += f" request_id={request_id}"
    return HostResponseError(f"{code}: AstroPhoto HTTP {response.status_code}{suffix}", response.status_code,
                             code=code, fields=fields, request_id=request_id, evidence=evidence)
