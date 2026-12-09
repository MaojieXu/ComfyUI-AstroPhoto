"""Storage error envelope and HTTP mapping."""

from aiohttp import web

from ..core.error_catalog import spec_for


def storage_error_response(exc, request_id, *, invalid_request_status=422, event_id=None,
                          evidence=None):
    code = exc.code
    status = invalid_request_status if code == "INVALID_REQUEST" else spec_for(code).http_status
    error = {"code": code, "message": str(exc)}
    if exc.details is not None:
        error["details"] = exc.details
    if event_id:
        error["event_id"] = event_id
    if evidence is not None:
        error["stage"] = evidence.stage
        error["reason_code"] = evidence.reason_code
    return web.json_response({"error": error, "request_id": request_id}, status=status,
                             headers={"Cache-Control": "no-store", "X-Request-ID": request_id})
