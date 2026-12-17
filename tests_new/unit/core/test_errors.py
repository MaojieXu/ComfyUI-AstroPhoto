import pytest

from astrophoto_new.core.error_catalog import ErrorCategory, ErrorCode
from astrophoto_new.core.errors import AstroPhotoError, ConfigurationError, FailureEvidence, WriteUnconfirmedError


def test_error_does_not_invent_failure_evidence():
    error = AstroPhotoError(ErrorCode.INVALID_REQUEST)
    assert error.code is ErrorCode.INVALID_REQUEST
    assert error.diagnostic is None
    assert error.details is None


def test_default_text_excludes_business_details_and_diagnostics():
    evidence = FailureEvidence("validate_request", "field_invalid", {"count": 2})
    details = {"fields": {"name": "required"}}
    error = AstroPhotoError(ErrorCode.INVALID_REQUEST, details=details, diagnostic=evidence)
    assert error.details == details
    assert error.diagnostic == evidence
    assert str(error) == "INVALID_REQUEST"


def test_raw_strings_cannot_bypass_the_catalog():
    with pytest.raises(TypeError):
        AstroPhotoError("INVALID_REQUEST")  # type: ignore[arg-type]


def test_configuration_failure_keeps_details_out_of_default_text():
    error = ConfigurationError(details={"fields": {"metadata": "unreadable"}})
    assert error.details == {"fields": {"metadata": "unreadable"}}
    assert str(error) == "CONFIGURATION_ERROR"


def test_unconfirmed_write_keeps_the_reference_for_reconciliation():
    evidence = FailureEvidence("validate_receipt", "operation_receipt_missing")
    error = WriteUnconfirmedError(details={"operation_id": "operation-1"}, diagnostic=evidence)
    assert error.code is ErrorCode.WRITE_UNCONFIRMED
    assert error.code.category is ErrorCategory.UNCERTAIN
    assert error.details == {"operation_id": "operation-1"}
    assert error.diagnostic == evidence
