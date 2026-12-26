"""Expose only declared error facts to HTTP clients."""

import errno

from aiohttp import web

from ..core.constants import WINDOWS_DISK_FULL_ERROR_CODE
from ..core.errors.catalog import ApplicationErrorCategory, ApplicationErrorCode
from ..core.errors.details import build_public_error
from ..core.errors.exceptions import AstroPhotoError, OperationFailureEvidence

HTTP_STATUS_BY_ERROR_CATEGORY = {
    ApplicationErrorCategory.VALIDATION: 422,
    ApplicationErrorCategory.DENIED: 403,
    ApplicationErrorCategory.NOT_FOUND: 404,
    ApplicationErrorCategory.CONFLICT: 409,
    ApplicationErrorCategory.UNCERTAIN: 409,
    ApplicationErrorCategory.UNAVAILABLE: 503,
    ApplicationErrorCategory.INTERNAL: 500,
}
HTTP_STATUS_BY_ERROR_CODE = {
    ApplicationErrorCode.DATABASE_BUSY: 423,
    ApplicationErrorCode.INSUFFICIENT_DISK_SPACE: 507,
    ApplicationErrorCode.DATABASE_INVALID: 503,
    ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH: 503,
    ApplicationErrorCode.DATABASE_IDENTITY_MISMATCH: 503,
    ApplicationErrorCode.DATABASE_TARGET_EXISTS: 409,
}


def map_error_to_http_status(application_error_code: ApplicationErrorCode) -> int:
    """Map one stable application error code to its HTTP status."""
    return HTTP_STATUS_BY_ERROR_CODE.get(
        application_error_code,
        HTTP_STATUS_BY_ERROR_CATEGORY[application_error_code.public_error_category],
    )


def build_internal_error(failure_observation_stage: str = "dispatch_handler") -> AstroPhotoError:
    """Build an internal failure with non-public diagnostic evidence."""
    return AstroPhotoError(
        ApplicationErrorCode.INTERNAL_ERROR,
        failure_diagnostic_evidence=OperationFailureEvidence(failure_observation_stage, "handler_exception"),
    )


def classify_request_failure(operation_failure_error: Exception) -> AstroPhotoError:
    """Translate one handler exception into a safe application failure.

    Args:
        operation_failure_error: Exception raised while handling the request.

    Returns:
        Protocol-safe application failure retaining only approved classifications.
    """
    if isinstance(operation_failure_error, AstroPhotoError):
        return operation_failure_error
    if isinstance(operation_failure_error, OSError) and (
        operation_failure_error.errno == errno.ENOSPC or getattr(operation_failure_error, "winerror", None) == WINDOWS_DISK_FULL_ERROR_CODE
    ):
        return AstroPhotoError(
            ApplicationErrorCode.INSUFFICIENT_DISK_SPACE,
            failure_diagnostic_evidence=OperationFailureEvidence("write_file", "insufficient_disk_space"),
        )
    return build_internal_error()


def build_error_response(
    operation_failure_error: AstroPhotoError,
    request_correlation_id: str,
    *,
    http_client_error: web.HTTPClientError | None = None,
    is_native_route: bool = False,
    allowed_public_fields: frozenset[str] = frozenset(),
) -> web.Response:
    """Build one protocol-safe JSON error response and optional native headers.

    Args:
        operation_failure_error: Application failure whose public fields are exposed.
        request_correlation_id: Request identifier included in headers and JSON.
        http_client_error: Optional aiohttp client error supplying the HTTP status.
        is_native_route: Whether native failure headers should be appended.
        allowed_public_fields: Input field names permitted in public validation details.

    Returns:
        JSON response containing only filtered public failure information.
    """
    response_status_code = (
        http_client_error.status
        if http_client_error is not None
        else map_error_to_http_status(operation_failure_error.application_error_code)
    )
    public_error_payload = build_public_error(operation_failure_error, allowed_public_fields)
    error_response_headers = {"Cache-Control": "no-store", "X-Request-ID": request_correlation_id}
    if is_native_route:
        error_response_headers["X-AstroPhoto-Error-Code"] = operation_failure_error.application_error_code.value
        for public_error_field, header_suffix_text in (("stage", "Stage"), ("reason_code", "Reason")):
            public_header_value = public_error_payload.get(public_error_field)
            if isinstance(public_header_value, str):
                error_response_headers[f"X-AstroPhoto-Failure-{header_suffix_text}"] = public_header_value
    return web.json_response(
        {"error": public_error_payload, "request_id": request_correlation_id},
        status=response_status_code,
        headers=error_response_headers,
    )
