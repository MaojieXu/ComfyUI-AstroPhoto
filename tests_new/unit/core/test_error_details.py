import json

import pytest

from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.error_details import public_error
from astrophoto_new.core.errors import AstroPhotoError, FailureEvidence
from astrophoto_new.core.logging.processors import render_event


def test_every_error_has_a_safe_readable_message():
    for code in ErrorCode:
        error = public_error(AstroPhotoError(code, details={"input": "private"}))
        assert error["code"] == code.value
        assert isinstance(error["message"], str) and " " in error["message"] and "private" not in str(error)


def test_invalid_request_filters_unknown_fields_and_diagnostics_like_logs():
    exc = AstroPhotoError(
        ErrorCode.INVALID_REQUEST,
        details={"field": "private", "validation_type": "missing", "input": "private"},
        diagnostic=FailureEvidence("private\nheader", "missing", {"input": "private"}),
    )
    error = public_error(exc, frozenset({"name"}))
    assert error["details"] == {"validation_type": "missing"}
    raw = render_event("ERROR", {"event": "test.request", "error": exc}, "runtime")
    assert raw is not None
    event = json.loads(raw)
    for projection in (error, event["attributes"]):
        assert projection["reason_code"] == "missing"
        assert "stage" not in projection and "private" not in str(projection)


@pytest.mark.parametrize("reason", ["name_taken", "type_locked", "inactive_member", "in_use", "confirmation_invalid"])
def test_equipment_conflict_only_returns_declared_reasons(reason):
    error = AstroPhotoError(ErrorCode.EQUIPMENT_CONFLICT, details={"reason": reason, "confirmation": "private"})
    assert public_error(error)["details"] == {"reason": reason}
    invalid = AstroPhotoError(ErrorCode.EQUIPMENT_CONFLICT, details={"reason": "unexpected"})
    assert "details" not in public_error(invalid)


def test_fields_require_both_a_declared_key_and_safe_reason():
    error = AstroPhotoError(
        ErrorCode.EQUIPMENT_VALIDATION_FAILED,
        details={"fields": {"name": "secret", "unknown": "required", "camera_id": "missing_equipment"}},
    )
    assert public_error(error, frozenset({"camera_id", "name"}))["details"] == {"fields": {"camera_id": "missing_equipment"}}
