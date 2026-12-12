"""Translate device and optical-train validation errors for their consumers."""

from ..core.errors import FailureEvidence, StorageError


def validation_error(exc, location):
    errors = exc.errors(include_url=False, include_context=False, include_input=False)
    unknown = next((error for error in errors if error["type"] == "extra_forbidden"), None)
    if location == "query" and unknown:
        return StorageError("INVALID_REQUEST")
    error = unknown or errors[0]
    field = str(error["loc"][0]) if error["loc"] else "body"
    reason = {"missing": "required", "required": "required", "extra_forbidden": "unknown_field",
              "duplicate": "duplicate"}.get(error["type"], "invalid_value")
    return StorageError("EQUIPMENT_VALIDATION_FAILED", details={"fields": {field: reason}},
                        diagnostic=FailureEvidence("validate_input", "validate_input"))


INPUT_POLICY = {
    "validation_error": validation_error,
    "single_query_values": True,
    "invalid_request_status": 400,
}
