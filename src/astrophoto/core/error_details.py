"""Public error messages and approved diagnostic facts shared by protocol adapters."""

import re
from collections.abc import Mapping

from pydantic import BaseModel, ValidationError

from .error_catalog import ErrorCategory, ErrorCode
from .errors import AstroPhotoError, FailureEvidence

_TOKEN = re.compile(r"[a-zA-Z0-9_-]{1,128}")
_DIAGNOSTIC = re.compile(r"[a-z][a-z0-9_]{0,63}")
_MESSAGES = {
    ErrorCode.INVALID_REQUEST: "Check the request format and input values.",
    ErrorCode.UNKNOWN_CATEGORY: "The requested tool category is unavailable.",
    ErrorCode.UNKNOWN_TOOL: "The requested tool is unavailable.",
    ErrorCode.EQUIPMENT_VALIDATION_FAILED: "Check the equipment details.",
    ErrorCode.EQUIPMENT_CONFLICT: "The requested change conflicts with existing equipment or its references.",
    ErrorCode.UNAUTHORIZED_STORAGE_OPERATION: "Access to this storage operation was denied.",
    ErrorCode.UNAUTHORIZED_EQUIPMENT_OPERATION: "Access to this equipment operation was denied.",
    ErrorCode.UNAUTHORIZED_LIBRARY_OPERATION: "Access to this library operation was denied.",
    ErrorCode.UNAUTHORIZED_CANVAS_OPERATION: "Access to this canvas operation was denied.",
    ErrorCode.TARGET_INSTANCE_MISMATCH: "The target instance has changed. Refresh before continuing.",
    ErrorCode.STORAGE_NOT_OPEN: "Storage is not open.",
    ErrorCode.CACHE_UNAVAILABLE: "Canvas cache is unavailable until the next successful startup.",
    ErrorCode.ASSET_FILE_UNAVAILABLE: "A registered asset file is missing, unreadable or changed.",
    ErrorCode.REVISION_CONFLICT: "The record has changed. Review the current version before saving.",
    ErrorCode.RESOURCE_NOT_FOUND: "The requested resource was not found.",
    ErrorCode.CONFIGURATION_ERROR: "Check the AstroPhoto configuration.",
    ErrorCode.INTERNAL_ERROR: "An internal error prevented AstroPhoto from completing this operation.",
    ErrorCode.WRITE_UNCONFIRMED: "The write could not be confirmed. Check the saved data before retrying.",
    ErrorCode.DATABASE_BUSY: "The database is busy.",
    ErrorCode.DATABASE_READ_ONLY: "The database is read-only.",
    ErrorCode.DATABASE_UNAVAILABLE: "The database is unavailable.",
    ErrorCode.DATABASE_IO_ERROR: "The database encountered an I/O error.",
    ErrorCode.DATABASE_INVALID: "The database failed validation.",
    ErrorCode.DATABASE_SCHEMA_MISMATCH: "The database structure does not match this installation.",
    ErrorCode.DATABASE_IDENTITY_MISMATCH: "The database does not belong to the selected storage instance.",
    ErrorCode.DATABASE_TARGET_EXISTS: "The database destination already exists.",
    ErrorCode.DATABASE_WAL_UNAVAILABLE: "Database write-ahead logging is unavailable.",
    ErrorCode.INSUFFICIENT_DISK_SPACE: "There is not enough disk space to complete this operation.",
}


def validation_failure(model: type[BaseModel], exc: ValidationError, *, location: str | None = None) -> AstroPhotoError:
    """Retain declared field names only. Never copy Pydantic's message, input or arbitrary context."""
    issue = exc.errors(include_input=False, include_url=False)[0]
    reason = issue["type"]
    details: dict[str, object] = {"validation_type": reason}
    if location:
        details["location"] = location
    if issue["loc"]:
        key = issue["loc"][0]
        if isinstance(key, str) and key in model.model_fields:
            details["field"] = key
    else:
        pair = issue.get("ctx", {}).get("related_fields")
        if isinstance(pair, tuple) and len(pair) == 2 and all(isinstance(k, str) and k in model.model_fields for k in pair):
            details["related_fields"] = pair
    return AstroPhotoError(ErrorCode.INVALID_REQUEST, details=details, diagnostic=FailureEvidence("validate_input", reason))


def diagnostic_label(value: object) -> str | None:
    return value if isinstance(value, str) and _DIAGNOSTIC.fullmatch(value) else None


def public_token(value: object) -> str | None:
    return value if isinstance(value, str) and _TOKEN.fullmatch(value) else None


def _public_reference(details: Mapping[str, object]) -> dict[str, object]:
    public = {}
    for key in ("operation_id", "record_id", "resource_id"):
        value = details.get(key)
        if type(value) is int or public_token(value):
            public[key] = value
    return public


_FIELD_REASONS = frozenset(
    {"required", "duplicate", "invalid_value", "invalid_cursor", "unknown_field", "duplicate_selector", "missing_equipment"}
)
_EQUIPMENT_REASONS = frozenset({"name_taken", "type_locked", "inactive_member", "in_use", "confirmation_invalid"})


def _public_details(exc: AstroPhotoError, public_fields: frozenset[str]) -> dict[str, object]:
    details = exc.details or {}
    reason = details.get("reason")
    if exc.code == ErrorCode.ASSET_FILE_UNAVAILABLE and reason in ("missing", "unavailable", "changed"):
        file_id = details.get("file_id")
        if type(file_id) is int and file_id > 0:
            return {"reason": reason, "file_id": file_id}
    if exc.code == ErrorCode.EQUIPMENT_CONFLICT and isinstance(reason, str) and reason in _EQUIPMENT_REASONS:
        return {"reason": reason}
    if exc.code == ErrorCode.REVISION_CONFLICT and reason in ("save_as_required", "import_settings_changed"):
        return {"reason": reason}
    if exc.code == ErrorCode.WRITE_UNCONFIRMED:
        return _public_reference(details)
    fields = details.get("fields")
    if exc.code.category == ErrorCategory.VALIDATION and isinstance(fields, Mapping):
        safe = {key: value for key, value in fields.items() if key in public_fields and isinstance(value, str) and value in _FIELD_REASONS}
        if safe:
            return {"fields": safe}
    if exc.code == ErrorCode.INVALID_REQUEST:
        public: dict[str, object] = {}
        if reason == "ambiguous_session" and isinstance(candidates := details.get("candidates"), list):
            # Only session selector labels belong in a response. Never pass through raw records.
            public["reason"] = reason
            public["candidates"] = [
                {key: item.get(key) for key in ("id", "observing_date", "location")}
                for item in candidates[:10]
                if isinstance(item, Mapping)
            ]
        for key in ("location", "validation_type"):
            if value := public_token(details.get(key)):
                public[key] = value
        if (field := public_token(details.get("field"))) and field in public_fields:
            public["field"] = field
        pair = details.get("related_fields")
        if isinstance(pair, tuple) and len(pair) == 2 and all(isinstance(k, str) and k in public_fields for k in pair):
            public["related_fields"] = list(pair)
        return public
    return {}


def public_error(exc: AstroPhotoError, public_fields: frozenset[str] = frozenset()) -> dict[str, object]:
    error: dict[str, object] = {"code": exc.code.value, "message": _MESSAGES[exc.code]}
    if details := _public_details(exc, public_fields):
        error["details"] = details
    if evidence := exc.diagnostic:
        if stage := diagnostic_label(evidence.stage):
            error["stage"] = stage
        if reason := diagnostic_label(evidence.reason_code):
            error["reason_code"] = reason
        if exc.code == ErrorCode.WRITE_UNCONFIRMED and evidence.reason_code == "receipt_invalid":
            error["message"] = "The write committed but the receipt is unavailable. Verify the record. Do not replay the write."
    return error
