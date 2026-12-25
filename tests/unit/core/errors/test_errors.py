"""Check application error construction and failure propagation."""

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCategory, ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, OperationFailureEvidence, StartupConfigurationError, WriteUnconfirmedError


def test_error_does_not_invent_failure_evidence():
    constructed_application_error = AstroPhotoError(ApplicationErrorCode.INVALID_REQUEST)
    assert constructed_application_error.application_error_code is ApplicationErrorCode.INVALID_REQUEST
    assert constructed_application_error.failure_diagnostic_evidence is None
    assert constructed_application_error.public_error_details is None


def test_default_text_excludes_business_details_and_diagnostics():
    operation_failure_evidence = OperationFailureEvidence("validate_request", "field_invalid", {"count": 2})
    business_error_details = {"fields": {"name": "required"}}
    constructed_application_error = AstroPhotoError(
        ApplicationErrorCode.INVALID_REQUEST,
        public_error_details=business_error_details,
        failure_diagnostic_evidence=operation_failure_evidence,
    )
    assert constructed_application_error.public_error_details == business_error_details
    assert constructed_application_error.failure_diagnostic_evidence == operation_failure_evidence
    assert str(constructed_application_error) == "INVALID_REQUEST"


def test_raw_strings_cannot_bypass_the_catalog():
    with pytest.raises(TypeError):
        AstroPhotoError("INVALID_REQUEST")  # type: ignore[arg-type]


def test_configuration_failure_keeps_details_out_of_default_text():
    startup_configuration_error = StartupConfigurationError(
        public_error_details={"fields": {"metadata": "unreadable"}}
    )
    assert startup_configuration_error.public_error_details == {"fields": {"metadata": "unreadable"}}
    assert str(startup_configuration_error) == "CONFIGURATION_ERROR"


def test_unconfirmed_write_keeps_the_reference_for_reconciliation():
    operation_failure_evidence = OperationFailureEvidence("validate_receipt", "operation_receipt_missing")
    unconfirmed_write_error = WriteUnconfirmedError(
        public_error_details={"operation_id": "operation-1"},
        failure_diagnostic_evidence=operation_failure_evidence,
    )
    assert unconfirmed_write_error.application_error_code is ApplicationErrorCode.WRITE_UNCONFIRMED
    assert unconfirmed_write_error.application_error_code.public_error_category is ApplicationErrorCategory.UNCERTAIN
    assert unconfirmed_write_error.public_error_details == {"operation_id": "operation-1"}
    assert unconfirmed_write_error.failure_diagnostic_evidence == operation_failure_evidence
