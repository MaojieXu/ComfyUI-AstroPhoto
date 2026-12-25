"""Check protocol-safe HTTP error mapping and response projection."""

import json

import pytest

from astrophoto.api.errors import build_error_response, map_error_to_http_status
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, OperationFailureEvidence, WriteUnconfirmedError


@pytest.mark.parametrize(
    "application_error_code,expected_http_status",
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
def test_error_code_maps_to_http_status(application_error_code, expected_http_status):
    """Map each stable application error code to its public HTTP status."""
    assert map_error_to_http_status(application_error_code) == expected_http_status


def test_error_projection_omits_private_facts_and_unsafe_headers():
    """Hide private diagnostic text and unsafe header labels from error responses."""
    operation_failure_error = AstroPhotoError(
        ApplicationErrorCode.INTERNAL_ERROR,
        public_error_details={"token": "secret"},
        failure_diagnostic_evidence=OperationFailureEvidence("secret\nheader", "failed", {"path": "secret"}),
    )
    error_http_response = build_error_response(operation_failure_error, "id", is_native_route=True)
    assert b"secret" not in error_http_response.body
    assert "X-AstroPhoto-Failure-Stage" not in error_http_response.headers
    assert error_http_response.headers["X-AstroPhoto-Failure-Reason"] == "failed"


def test_uncertain_response_only_exposes_lookup_keys():
    """Expose only approved lookup identifiers for an uncertain write response."""
    uncertain_error_response = build_error_response(
        WriteUnconfirmedError(
            public_error_details={"record_id": 7, "operation_id": "op-1", "name": "private"}
        ),
        "id",
    )
    assert json.loads(uncertain_error_response.body)["error"]["details"] == {
        "record_id": 7,
        "operation_id": "op-1",
    }
