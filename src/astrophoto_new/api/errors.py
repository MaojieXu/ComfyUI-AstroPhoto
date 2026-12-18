"""Expose only declared error facts to HTTP clients."""

import errno
from collections.abc import Mapping

from aiohttp import web

from ..core.error_catalog import ErrorCategory, ErrorCode
from ..core.error_details import PUBLIC_TOKEN, public_reference
from ..core.errors import AstroPhotoError, FailureEvidence

_CATEGORY_STATUS = {
    ErrorCategory.VALIDATION: 422,
    ErrorCategory.DENIED: 403,
    ErrorCategory.NOT_FOUND: 404,
    ErrorCategory.CONFLICT: 409,
    ErrorCategory.UNCERTAIN: 409,
    ErrorCategory.UNAVAILABLE: 503,
    ErrorCategory.INTERNAL: 500,
}
_STATUS = {
    ErrorCode.DATABASE_BUSY: 423,
    ErrorCode.INSUFFICIENT_DISK_SPACE: 507,
    ErrorCode.DATABASE_INVALID: 503,
    ErrorCode.DATABASE_SCHEMA_MISMATCH: 503,
    ErrorCode.DATABASE_IDENTITY_MISMATCH: 503,
    ErrorCode.DATABASE_TARGET_EXISTS: 409,
}
_FIELD_REASONS = frozenset(
    {"required", "duplicate", "invalid_value", "invalid_cursor", "unknown_field", "duplicate_selector", "missing_equipment"}
)


def field_reason(validation_type: str) -> str:
    if validation_type == "missing":
        return "required"
    return validation_type if validation_type in _FIELD_REASONS else "invalid_value"


def http_status(code: ErrorCode) -> int:
    return _STATUS.get(code, _CATEGORY_STATUS[code.category])


def internal_error(stage: str = "dispatch_handler") -> AstroPhotoError:
    return AstroPhotoError(ErrorCode.INTERNAL_ERROR, diagnostic=FailureEvidence(stage, "handler_exception"))


def request_failure(exc: Exception) -> AstroPhotoError:
    if isinstance(exc, AstroPhotoError):
        return exc
    if isinstance(exc, OSError) and (exc.errno == errno.ENOSPC or getattr(exc, "winerror", None) == 112):
        return AstroPhotoError(ErrorCode.INSUFFICIENT_DISK_SPACE, diagnostic=FailureEvidence("write_file", "insufficient_disk_space"))
    return internal_error()


def _public_details(exc: AstroPhotoError, public_fields: frozenset[str]) -> dict[str, object]:
    details = exc.details or {}
    if exc.code == ErrorCode.REVISION_CONFLICT and details.get("reason") == "save_as_required":
        return {"reason": "save_as_required"}
    fields = details.get("fields")
    if exc.code.category == ErrorCategory.VALIDATION and isinstance(fields, Mapping):
        safe = {
            key: reason for key, reason in fields.items() if key in public_fields and isinstance(reason, str) and reason in _FIELD_REASONS
        }
        return {"fields": safe} if safe else {}
    if exc.code == ErrorCode.INVALID_REQUEST:
        keys = ("location", "field", "validation_type")
    elif exc.code == ErrorCode.WRITE_UNCONFIRMED:
        return public_reference(details)
    else:
        return {}
    public: dict[str, object] = {}
    for key in keys:
        value = details.get(key)
        if key == "field" and (not isinstance(value, str) or value not in public_fields):
            continue
        if isinstance(value, str) and PUBLIC_TOKEN.fullmatch(value):
            public[key] = value
    return public


def error_response(
    exc: AstroPhotoError, request_id: str, *, invalid_status: int = 422, native: bool = False, public_fields: frozenset[str] = frozenset()
) -> web.Response:
    status = invalid_status if exc.code == ErrorCode.INVALID_REQUEST else http_status(exc.code)
    error: dict[str, object] = {"code": exc.code.value, "message": exc.code.value}
    headers = {"Cache-Control": "no-store", "X-Request-ID": request_id}
    if details := _public_details(exc, public_fields):
        error["details"] = details
    if native:
        headers["X-AstroPhoto-Error-Code"] = exc.code.value
    if evidence := exc.diagnostic:
        for key, value, suffix in (("stage", evidence.stage, "Stage"), ("reason_code", evidence.reason_code, "Reason")):
            if PUBLIC_TOKEN.fullmatch(value):
                error[key] = value
                if native:
                    headers[f"X-AstroPhoto-Failure-{suffix}"] = value
    return web.json_response({"error": error, "request_id": request_id}, status=status, headers=headers)
