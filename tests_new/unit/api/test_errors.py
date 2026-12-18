import json

import pytest

from astrophoto_new.api.errors import error_response, http_status
from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError, FailureEvidence, WriteUnconfirmedError


@pytest.mark.parametrize(
    "code,status",
    [
        (ErrorCode.DATABASE_BUSY, 423),
        (ErrorCode.DATABASE_INVALID, 503),
        (ErrorCode.DATABASE_READ_ONLY, 503),
        (ErrorCode.INSUFFICIENT_DISK_SPACE, 507),
        (ErrorCode.INVALID_REQUEST, 422),
        (ErrorCode.WRITE_UNCONFIRMED, 409),
        (ErrorCode.RESOURCE_NOT_FOUND, 404),
        (ErrorCode.UNAUTHORIZED_LIBRARY_OPERATION, 403),
        (ErrorCode.INTERNAL_ERROR, 500),
    ],
)
def test_transport_status(code, status):
    assert http_status(code) == status


def test_error_projection_omits_private_facts_and_unsafe_headers():
    exc = AstroPhotoError(
        ErrorCode.INTERNAL_ERROR, details={"token": "secret"}, diagnostic=FailureEvidence("secret\nheader", "failed", {"path": "secret"})
    )
    response = error_response(exc, "id", native=True)
    assert b"secret" not in response.body
    assert "X-AstroPhoto-Failure-Stage" not in response.headers
    assert response.headers["X-AstroPhoto-Failure-Reason"] == "failed"


def test_uncertain_response_only_exposes_lookup_keys():
    response = error_response(WriteUnconfirmedError(details={"record_id": 7, "operation_id": "op-1", "name": "private"}), "id")
    assert json.loads(response.body)["error"]["details"] == {"record_id": 7, "operation_id": "op-1"}
