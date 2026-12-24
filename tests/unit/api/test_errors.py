import json

import pytest

from astrophoto.api.errors import error_response, http_status
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, OperationFailureEvidence, WriteUnconfirmedError


@pytest.mark.parametrize(
    "code,status",
    [
        (ApplicationErrorCode.DATABASE_BUSY, 423),
        (ApplicationErrorCode.DATABASE_INVALID, 503),
        (ApplicationErrorCode.DATABASE_READ_ONLY, 503),
        (ApplicationErrorCode.INSUFFICIENT_DISK_SPACE, 507),
        (ApplicationErrorCode.INVALID_REQUEST, 422),
        (ApplicationErrorCode.WRITE_UNCONFIRMED, 409),
        (ApplicationErrorCode.RESOURCE_NOT_FOUND, 404),
        (ApplicationErrorCode.UNAUTHORIZED_LIBRARY_OPERATION, 403),
        (ApplicationErrorCode.INTERNAL_ERROR, 500),
    ],
)
def test_transport_status(code, status):
    assert http_status(code) == status


def test_error_projection_omits_private_facts_and_unsafe_headers():
    exc = AstroPhotoError(
        ApplicationErrorCode.INTERNAL_ERROR,
        details={"token": "secret"},
        diagnostic=OperationFailureEvidence("secret\nheader", "failed", {"path": "secret"}),
    )
    response = error_response(exc, "id", native=True)
    assert b"secret" not in response.body
    assert "X-AstroPhoto-Failure-Stage" not in response.headers
    assert response.headers["X-AstroPhoto-Failure-Reason"] == "failed"


def test_uncertain_response_only_exposes_lookup_keys():
    response = error_response(WriteUnconfirmedError(details={"record_id": 7, "operation_id": "op-1", "name": "private"}), "id")
    assert json.loads(response.body)["error"]["details"] == {"record_id": 7, "operation_id": "op-1"}
