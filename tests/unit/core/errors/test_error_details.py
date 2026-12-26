"""Check which diagnostic details can cross the public boundary."""

import json

import pytest
from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model, model_validator
from pydantic_core import PydanticCustomError

from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.details import build_public_error, build_validation_failure
from astrophoto.core.errors.exceptions import AstroPhotoError, OperationFailureEvidence, WriteUnconfirmedError
from astrophoto.core.logging.processors import render_log_event


@pytest.mark.parametrize(
    ("application_error_code", "expected_public_message"),
    [
        (ApplicationErrorCode.INVALID_REQUEST, "Check the request format and input values."),
        (ApplicationErrorCode.UNKNOWN_CATEGORY, "The requested tool category is unavailable."),
        (ApplicationErrorCode.UNKNOWN_TOOL, "The requested tool is unavailable."),
        (ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED, "Check the equipment details."),
        (ApplicationErrorCode.EQUIPMENT_CONFLICT, "The requested change conflicts with existing equipment or its references."),
        (ApplicationErrorCode.UNAUTHORIZED_STORAGE_OPERATION, "Access to this storage operation was denied."),
        (ApplicationErrorCode.UNAUTHORIZED_EQUIPMENT_OPERATION, "Access to this equipment operation was denied."),
        (ApplicationErrorCode.UNAUTHORIZED_LIBRARY_OPERATION, "Access to this library operation was denied."),
        (ApplicationErrorCode.UNAUTHORIZED_CANVAS_OPERATION, "Access to this canvas operation was denied."),
        (ApplicationErrorCode.TARGET_INSTANCE_MISMATCH, "The target instance has changed. Refresh before continuing."),
        (ApplicationErrorCode.STORAGE_NOT_OPEN, "Storage is not open."),
        (ApplicationErrorCode.CACHE_UNAVAILABLE, "Canvas cache is unavailable until the next successful startup."),
        (ApplicationErrorCode.ASSET_FILE_UNAVAILABLE, "A registered asset file is missing, unreadable or changed."),
        (ApplicationErrorCode.REVISION_CONFLICT, "The record has changed. Review the current version before saving."),
        (ApplicationErrorCode.RESOURCE_NOT_FOUND, "The requested resource was not found."),
        (ApplicationErrorCode.CONFIGURATION_ERROR, "Check the AstroPhoto configuration."),
        (ApplicationErrorCode.INTERNAL_ERROR, "An internal error prevented AstroPhoto from completing this operation."),
        (ApplicationErrorCode.WRITE_UNCONFIRMED, "The write could not be confirmed. Check the saved data before retrying."),
        (ApplicationErrorCode.DATABASE_BUSY, "The database is busy."),
        (ApplicationErrorCode.DATABASE_READ_ONLY, "The database is read-only."),
        (ApplicationErrorCode.DATABASE_UNAVAILABLE, "The database is unavailable."),
        (ApplicationErrorCode.DATABASE_IO_ERROR, "The database encountered an I/O error."),
        (ApplicationErrorCode.DATABASE_INVALID, "The database failed validation."),
        (ApplicationErrorCode.DATABASE_SCHEMA_MISMATCH, "The database structure does not match this installation."),
        (ApplicationErrorCode.DATABASE_IDENTITY_MISMATCH, "The database does not belong to the selected storage instance."),
        (ApplicationErrorCode.DATABASE_TARGET_EXISTS, "The database destination already exists."),
        (ApplicationErrorCode.INSUFFICIENT_DISK_SPACE, "There is not enough disk space to complete this operation."),
    ],
)
def test_default_messages_keep_the_english_contract(application_error_code, expected_public_message):
    assert build_public_error(AstroPhotoError(application_error_code))["message"] == expected_public_message


def test_every_application_error_has_safe_readable_message():
    for application_error_code in ApplicationErrorCode:
        public_error_payload = build_public_error(AstroPhotoError(application_error_code, public_error_details={"input": "private"}))
        assert public_error_payload["code"] == application_error_code.value
        assert (
            isinstance(public_error_payload["message"], str)
            and " " in public_error_payload["message"]
            and "private" not in str(public_error_payload)
        )


def test_invalid_request_filters_unknown_fields_and_diagnostics_like_logs():
    invalid_request_error = AstroPhotoError(
        ApplicationErrorCode.INVALID_REQUEST,
        public_error_details={"field": "private", "validation_type": "missing", "input": "private"},
        failure_diagnostic_evidence=OperationFailureEvidence("private\nheader", "missing", {"input": "private"}),
    )
    public_error_response = build_public_error(invalid_request_error, frozenset({"name"}))
    assert public_error_response["details"] == {"validation_type": "missing"}
    encoded_log_bytes = render_log_event(
        "ERROR",
        {"event": "test.request", "error": invalid_request_error},
        "runtime",
    )
    assert encoded_log_bytes is not None
    parsed_log_event = json.loads(encoded_log_bytes)
    for public_error_projection in (
        public_error_response,
        parsed_log_event["attributes"],
    ):
        assert public_error_projection["reason_code"] == "missing"
        assert "stage" not in public_error_projection and "private" not in str(public_error_projection)


def test_ambiguous_session_exposes_only_first_ten_selector_labels():
    observing_session_candidates = [
        {"id": session_record_id, "observing_date": "2026-12-24", "location": "Field", "notes": "private"}
        for session_record_id in range(1, 12)
    ]
    ambiguous_session_error = AstroPhotoError(
        ApplicationErrorCode.INVALID_REQUEST,
        public_error_details={"reason": "ambiguous_session", "candidates": observing_session_candidates},
    )

    public_error_response = build_public_error(ambiguous_session_error)

    assert public_error_response["details"] == {
        "reason": "ambiguous_session",
        "candidates": [
            {"id": session_record_id, "observing_date": "2026-12-24", "location": "Field"} for session_record_id in range(1, 11)
        ],
    }


@pytest.mark.parametrize(
    "declared_conflict_reason",
    ["name_taken", "type_locked", "inactive_member", "in_use", "confirmation_invalid"],
)
def test_equipment_conflict_only_returns_declared_reasons(
    declared_conflict_reason,
):
    conflict_application_error = AstroPhotoError(
        ApplicationErrorCode.EQUIPMENT_CONFLICT,
        public_error_details={"reason": declared_conflict_reason, "confirmation": "private"},
    )
    assert build_public_error(conflict_application_error)["details"] == {"reason": declared_conflict_reason}
    undeclared_reason_error = AstroPhotoError(
        ApplicationErrorCode.EQUIPMENT_CONFLICT,
        public_error_details={"reason": "unexpected"},
    )
    assert "details" not in build_public_error(undeclared_reason_error)


def test_equipment_fields_require_declared_key_and_safe_reason():
    field_validation_error = AstroPhotoError(
        ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED,
        public_error_details={"fields": {"name": "secret", "unknown": "required", "camera_id": "missing_equipment"}},
    )
    assert build_public_error(field_validation_error, frozenset({"camera_id", "name"}))["details"] == {
        "fields": {"camera_id": "missing_equipment"}
    }


def test_receipt_invalid_message_is_localized_without_changing_stable_fields():
    unconfirmed_write_error = WriteUnconfirmedError(
        public_error_details={"operation_id": "operation-1"},
        failure_diagnostic_evidence=OperationFailureEvidence("serialize_response", "receipt_invalid"),
    )
    english_public_error = build_public_error(unconfirmed_write_error)
    chinese_public_error = build_public_error(unconfirmed_write_error, public_message_locale="zh-CN")
    assert english_public_error["message"] == (
        "The write committed but the receipt is unavailable. Verify the record. Do not replay the write."
    )
    assert chinese_public_error["message"] == "写入已提交，但回执不可用。请核实记录，不要重放写入。"
    for stable_error_field_name in ("code", "details", "stage", "reason_code"):
        assert chinese_public_error[stable_error_field_name] == english_public_error[stable_error_field_name]


def test_locale_selection_preserves_identifiers_and_does_not_persist():
    conflict_application_error = AstroPhotoError(ApplicationErrorCode.EQUIPMENT_CONFLICT, public_error_details={"reason": "name_taken"})
    chinese_public_error = build_public_error(conflict_application_error, public_message_locale="zh-CN")
    english_public_error = build_public_error(conflict_application_error)
    assert chinese_public_error["message"] == "请求的更改与现有设备或其引用冲突。"
    assert chinese_public_error["code"] == english_public_error["code"] == "EQUIPMENT_CONFLICT"
    assert chinese_public_error["details"] == english_public_error["details"] == {"reason": "name_taken"}
    assert english_public_error["message"] == "The requested change conflicts with existing equipment or its references."


@pytest.mark.parametrize(
    ("invalid_input_values", "expected_validation_type", "expected_public_field"),
    [
        ({"id": 0}, "greater_than", "id"),
        ({"wire_id": 0}, "greater_than", "wire_id"),
        ({"undeclared": 1}, "extra_forbidden", None),
    ],
)
def test_validation_failure_exposes_declared_alias_and_omits_undeclared_field(
    invalid_input_values,
    expected_validation_type,
    expected_public_field,
):
    """Retain aliased public field names while rejecting undeclared input names."""

    aliased_validation_input_model = create_model(
        "AliasedValidationInput",
        __config__=ConfigDict(extra="forbid"),
        aliased_value=(int, Field(default=1, alias="id", gt=0)),
        validation_aliased_value=(int, Field(default=1, validation_alias="wire_id", gt=0)),
    )

    with pytest.raises(ValidationError) as captured_validation_error:
        aliased_validation_input_model.model_validate(invalid_input_values)

    request_validation_error = build_validation_failure(aliased_validation_input_model, captured_validation_error.value)

    expected_public_details = {"validation_type": expected_validation_type}
    if expected_public_field is not None:
        expected_public_details["field"] = expected_public_field
    assert request_validation_error.public_error_details == expected_public_details


def test_validation_failure_accepts_declared_related_field_aliases():
    """Expose related fields when every name is a declared input alias."""

    class AliasedRelatedInput(BaseModel):
        """Reject an alias pair when both public values are present."""

        first_declared_value: int = Field(alias="first")
        second_declared_value: int = Field(validation_alias="second")

        @model_validator(mode="after")
        def validate_alias_pair_conflict(self):
            """Raise one model-level validation error carrying related aliases."""
            if self.first_declared_value and self.second_declared_value:
                raise PydanticCustomError("alias_pair_conflict", "Alias pair conflict", {"related_fields": ("first", "second")})
            return self

    with pytest.raises(ValidationError) as captured_validation_error:
        AliasedRelatedInput.model_validate({"first": 1, "second": 2})

    request_validation_error = build_validation_failure(AliasedRelatedInput, captured_validation_error.value)

    assert request_validation_error.public_error_details == {
        "validation_type": "alias_pair_conflict",
        "related_fields": ("first", "second"),
    }
    complete_error_response = build_public_error(request_validation_error, frozenset({"first", "second"}))
    assert complete_error_response["details"]["related_fields"] == ["first", "second"]
    restricted_error_response = build_public_error(request_validation_error, frozenset({"first"}))
    assert restricted_error_response["details"] == {"validation_type": "alias_pair_conflict"}


@pytest.mark.parametrize("malformed_field_pair", [["first", "second"], ("first",), ("first", "second", "third"), ("first", [])])
def test_public_error_omits_malformed_related_field_pairs(malformed_field_pair):
    invalid_request_error = AstroPhotoError(
        ApplicationErrorCode.INVALID_REQUEST,
        public_error_details={"related_fields": malformed_field_pair},
    )
    assert "details" not in build_public_error(invalid_request_error, frozenset({"first", "second", "third"}))


def test_validation_failure_rejects_undeclared_related_fields():
    """Omit a related-field group when any name is not declared on the model."""

    class MixedRelatedInput(BaseModel):
        """Raise a related-field error mixing one alias and one undeclared name."""

        first_declared_value: int = Field(alias="first")

        @model_validator(mode="after")
        def validate_mixed_related_fields(self):
            """Raise one model-level validation error carrying an undeclared name."""
            raise PydanticCustomError("mixed_related_conflict", "Mixed related conflict", {"related_fields": ("first", "private")})

    with pytest.raises(ValidationError) as captured_validation_error:
        MixedRelatedInput.model_validate({"first": 1})

    request_validation_error = build_validation_failure(MixedRelatedInput, captured_validation_error.value)

    assert request_validation_error.public_error_details == {"validation_type": "mixed_related_conflict"}
