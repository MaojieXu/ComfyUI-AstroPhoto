import pytest

from astrophoto_new.core.error_catalog import ErrorCategory, ErrorCode


@pytest.mark.parametrize(
    ("value", "category"),
    [
        ("INVALID_REQUEST", ErrorCategory.VALIDATION),
        ("EQUIPMENT_CONFLICT", ErrorCategory.CONFLICT),
        ("CONFIGURATION_ERROR", ErrorCategory.INTERNAL),
        ("INTERNAL_ERROR", ErrorCategory.INTERNAL),
        ("WRITE_UNCONFIRMED", ErrorCategory.UNCERTAIN),
    ],
)
def test_error_category_contract(value, category):
    assert ErrorCode(value).category is category
