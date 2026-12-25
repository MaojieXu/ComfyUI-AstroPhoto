"""Check metadata consistency across public error codes."""

import pytest

from astrophoto.core.errors.catalog import ApplicationErrorCategory, ApplicationErrorCode


@pytest.mark.parametrize(
    ("serialized_error_code", "expected_error_category"),
    [
        ("INVALID_REQUEST", ApplicationErrorCategory.VALIDATION),
        ("EQUIPMENT_CONFLICT", ApplicationErrorCategory.CONFLICT),
        ("CONFIGURATION_ERROR", ApplicationErrorCategory.INTERNAL),
        ("INTERNAL_ERROR", ApplicationErrorCategory.INTERNAL),
        ("WRITE_UNCONFIRMED", ApplicationErrorCategory.UNCERTAIN),
    ],
)
def test_serialized_error_code_maps_to_expected_recovery_category(serialized_error_code, expected_error_category):
    assert ApplicationErrorCode(serialized_error_code).public_error_category is expected_error_category
