"""Safe errors from AstroPhoto HTTP requests and mutation receipts."""

import re
from uuid import UUID

from fastmcp.exceptions import ToolError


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
    def __init__(self, message, status, *, code=None, fields=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.fields = fields or {}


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


def error_details(response):
    try:
        payload = response.json()
    except (ValueError, RecursionError):
        return "HTTP_ERROR", {}
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        return "HTTP_ERROR", {}
    candidate = error.get("code")
    details = error.get("details")
    code = candidate if isinstance(candidate, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", candidate) else "HTTP_ERROR"
    return code, details if isinstance(details, dict) else {}


def http_error(response):
    code, details = error_details(response)
    fields = safe_fields(details)
    if code == "REVISION_CONFLICT" and isinstance(details.get("existing_path"), str):
        fields["existing_path"] = repr(details["existing_path"])
    suffix = "".join(f" {key}={value}" for key, value in sorted(fields.items()))
    return HostResponseError(f"{code}: AstroPhoto HTTP {response.status_code}{suffix}", response.status_code,
                             code=code, fields=fields)
