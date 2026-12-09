"""Library-specific mapping from public API failures to bounded tool errors."""

import re
from uuid import UUID

from ..errors import HostResponseError, ImportSchedulingError, error_details, error_evidence, error_ids, safe_fields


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
    suffix += error_evidence(response)
    request_id, event_id = error_ids(response)
    if request_id:
        suffix += f" request_id={request_id}"
    if event_id:
        suffix += f" event_id={event_id}"
    message = f"{code}: AstroPhoto HTTP {status}{suffix}"
    if (code == "IMPORT_SCHEDULING_FAILED" and "task" in fields and "operation_id" in fields
            and fields["task"] == "IMP-" + fields["operation_id"].replace("-", "")[:8].upper()):
        return ImportSchedulingError(message, fields["task"], fields["operation_id"])
    if fields.get("catalog_state") == "unconfirmed":
        message += "; files may already be deleted; query the original host before retrying"
    return HostResponseError(message, status, code=code, fields=fields,
                             request_id=request_id, event_id=event_id)


def _valid_id(value):
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False
