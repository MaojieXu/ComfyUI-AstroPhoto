"""Expose only declared error facts to HTTP clients."""

import errno

from aiohttp import web

from ..core.errors.catalog import ApplicationErrorCategory, ApplicationErrorCode
from ..core.errors.details import build_public_error
from ..core.errors.exceptions import AstroPhotoError, OperationFailureEvidence

_CATEGORY_STATUS = {
    ApplicationErrorCategory.VALIDATION: 422,
    ApplicationErrorCategory.DENIED: 403,
    ApplicationErrorCategory.NOT_FOUND: 404,
    ApplicationErrorCategory.CONFLICT: 409,
    ApplicationErrorCategory.UNCERTAIN: 409,
    ApplicationErrorCategory.UNAVAILABLE: 503,
    ApplicationErrorCategory.INTERNAL: 500,
}
_STATUS = {
    ApplicationErrorCode.DATABASE_BUSY: 423,
    ApplicationErrorCode.INSUFFICIENT_DISK_SPACE: 507,
    ApplicationErrorCode.DATABASE_INVALID: 503,
    ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH: 503,
    ApplicationErrorCode.DATABASE_IDENTITY_MISMATCH: 503,
    ApplicationErrorCode.DATABASE_TARGET_EXISTS: 409,
}


def http_status(code: ApplicationErrorCode) -> int:
    return _STATUS.get(code, _CATEGORY_STATUS[code.public_error_category])


def internal_error(stage: str = "dispatch_handler") -> AstroPhotoError:
    return AstroPhotoError(ApplicationErrorCode.INTERNAL_ERROR, diagnostic=OperationFailureEvidence(stage, "handler_exception"))


def request_failure(exc: Exception) -> AstroPhotoError:
    if isinstance(exc, AstroPhotoError):
        return exc
    if isinstance(exc, OSError) and (exc.errno == errno.ENOSPC or getattr(exc, "winerror", None) == 112):
        return AstroPhotoError(
            ApplicationErrorCode.INSUFFICIENT_DISK_SPACE, diagnostic=OperationFailureEvidence("write_file", "insufficient_disk_space")
        )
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
    error = build_public_error(exc, public_fields)
    headers = {"Cache-Control": "no-store", "X-Request-ID": request_id}
    if native:
        headers["X-AstroPhoto-Error-Code"] = exc.code.value
        for key, suffix in (("stage", "Stage"), ("reason_code", "Reason")):
            if isinstance(value := error.get(key), str):
                headers[f"X-AstroPhoto-Failure-{suffix}"] = value
    return web.json_response({"error": error, "request_id": request_id}, status=status, headers=headers)
