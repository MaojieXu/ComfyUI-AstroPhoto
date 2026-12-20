"""Expose only declared error facts to HTTP clients."""

import errno

from aiohttp import web

from ..core.error_catalog import ErrorCategory, ErrorCode
from ..core.error_details import public_error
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


def error_response(
    exc: AstroPhotoError,
    request_id: str,
    *,
    client_error: web.HTTPClientError | None = None,
    native: bool = False,
    public_fields: frozenset[str] = frozenset(),
) -> web.Response:
    status = client_error.status if client_error is not None else http_status(exc.code)
    error = public_error(exc, public_fields)
    headers = {"Cache-Control": "no-store", "X-Request-ID": request_id}
    if native:
        headers["X-AstroPhoto-Error-Code"] = exc.code.value
        for key, suffix in (("stage", "Stage"), ("reason_code", "Reason")):
            if isinstance(value := error.get(key), str):
                headers[f"X-AstroPhoto-Failure-{suffix}"] = value
    return web.json_response({"error": error, "request_id": request_id}, status=status, headers=headers)
