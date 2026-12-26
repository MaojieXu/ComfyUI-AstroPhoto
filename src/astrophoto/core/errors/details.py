"""Public error messages and approved diagnostic facts shared by protocol adapters."""

import re
from collections.abc import Mapping
from typing import TypeGuard

from pydantic import AliasChoices, AliasPath, BaseModel, ValidationError

from ..i18n import translate_public_message
from .catalog import ApplicationErrorCategory, ApplicationErrorCode
from .exceptions import AstroPhotoError, OperationFailureEvidence

_PUBLIC_TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,128}")
_DIAGNOSTIC_LABEL_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}")
_MAX_PUBLIC_SESSION_CANDIDATE_COUNT = 10


def _collect_declared_public_field_names(validation_input_model: type[BaseModel]) -> frozenset[str]:
    """Return Python field names and declared input aliases for one validation model.

    Args:
        validation_input_model: Input model whose public names may appear in validation errors.

    Returns:
        Declared Python field names plus simple validation aliases and alias-path roots.
    """
    declared_public_field_names = set(validation_input_model.model_fields)
    for model_field_definition in validation_input_model.model_fields.values():
        if isinstance(model_field_definition.alias, str):
            declared_public_field_names.add(model_field_definition.alias)
        field_validation_alias = model_field_definition.validation_alias
        validation_alias_options = (
            field_validation_alias.choices if isinstance(field_validation_alias, AliasChoices) else (field_validation_alias,)
        )
        for validation_alias_option in validation_alias_options:
            if isinstance(validation_alias_option, str):
                declared_public_field_names.add(validation_alias_option)
            elif isinstance(validation_alias_option, AliasPath) and validation_alias_option.path:
                alias_path_root = validation_alias_option.path[0]
                if isinstance(alias_path_root, str):
                    declared_public_field_names.add(alias_path_root)
    return frozenset(declared_public_field_names)


def _is_public_field_pair(candidate_field_names: object, public_field_names: frozenset[str]) -> TypeGuard[tuple[str, str]]:
    """Allow a pair only when both names are public at the current boundary.

    Args:
        candidate_field_names: Related fields supplied by a validator or service.
        public_field_names: Names declared by the model or allowed by the transport.
    """
    return (
        isinstance(candidate_field_names, tuple)
        and len(candidate_field_names) == 2
        and all(
            isinstance(related_field_name, str) and related_field_name in public_field_names for related_field_name in candidate_field_names
        )
    )


def build_validation_failure(
    validation_input_model: type[BaseModel], application_input_error: ValidationError, *, validation_field_location: str | None = None
) -> AstroPhotoError:
    """Retain declared public field names only. Never copy Pydantic's message, input or arbitrary context.

    Args:
        validation_input_model: Input model whose declared field names and input aliases may be exposed.
        application_input_error: Validation failure whose first issue supplies the safe reason code.
        validation_field_location: Optional public location label for the failed input value.
    """
    declared_public_field_names = _collect_declared_public_field_names(validation_input_model)
    first_validation_issue = application_input_error.errors(include_input=False, include_url=False)[0]
    validation_reason_code = first_validation_issue["type"]
    public_error_details: dict[str, object] = {"validation_type": validation_reason_code}
    if validation_field_location:
        public_error_details["location"] = validation_field_location
    if first_validation_issue["loc"]:
        error_field_name = first_validation_issue["loc"][0]
        if isinstance(error_field_name, str) and error_field_name in declared_public_field_names:
            public_error_details["field"] = error_field_name
    else:
        related_field_names = first_validation_issue.get("ctx", {}).get("related_fields")
        if _is_public_field_pair(related_field_names, declared_public_field_names):
            public_error_details["related_fields"] = related_field_names
    return AstroPhotoError(
        ApplicationErrorCode.INVALID_REQUEST,
        public_error_details=public_error_details,
        failure_diagnostic_evidence=OperationFailureEvidence("validate_input", validation_reason_code),
    )


def filter_diagnostic_label(diagnostic_field_value: object) -> str | None:
    """Reduce an internal diagnostic value to a public label."""
    return (
        diagnostic_field_value
        if isinstance(diagnostic_field_value, str) and _DIAGNOSTIC_LABEL_PATTERN.fullmatch(diagnostic_field_value)
        else None
    )


def filter_public_token(diagnostic_field_value: object) -> str | None:
    """Return a token only when it is safe to include in public diagnostics."""
    return (
        diagnostic_field_value
        if isinstance(diagnostic_field_value, str) and _PUBLIC_TOKEN_PATTERN.fullmatch(diagnostic_field_value)
        else None
    )


def _project_write_lookup_reference(public_error_details: Mapping[str, object]) -> dict[str, object]:
    """Expose only identifiers that let a caller reconcile an unconfirmed write.

    Args:
        public_error_details: Candidate details containing reference identifiers to filter.
    """
    filtered_public_details = {}
    for error_field_name in ("operation_id", "record_id", "resource_id"):
        diagnostic_field_value = public_error_details.get(error_field_name)
        if type(diagnostic_field_value) is int or filter_public_token(diagnostic_field_value):
            filtered_public_details[error_field_name] = diagnostic_field_value
    return filtered_public_details


_FIELD_FAILURE_REASONS = frozenset(
    {"required", "duplicate", "invalid_value", "invalid_cursor", "unknown_field", "duplicate_selector", "missing_equipment"}
)
_EQUIPMENT_CONFLICT_REASONS = frozenset({"name_taken", "type_locked", "inactive_member", "in_use", "confirmation_invalid"})


def _select_public_details(application_input_error: AstroPhotoError, public_field_names: frozenset[str]) -> dict[str, object]:
    """Select the detail fields allowed for this failure.

    Args:
        application_input_error: Application failure whose code and details determine allowed output.
        public_field_names: Field names approved by the public request contract.
    """
    public_error_details = application_input_error.public_error_details or {}
    application_error_code = application_input_error.application_error_code
    error_detail_reason = public_error_details.get("reason")
    if application_error_code == ApplicationErrorCode.ASSET_FILE_UNAVAILABLE and error_detail_reason in (
        "missing",
        "unavailable",
        "changed",
    ):
        unavailable_file_id = public_error_details.get("file_id")
        if type(unavailable_file_id) is int and unavailable_file_id > 0:
            return {"reason": error_detail_reason, "file_id": unavailable_file_id}
    if (
        application_error_code == ApplicationErrorCode.EQUIPMENT_CONFLICT
        and isinstance(error_detail_reason, str)
        and error_detail_reason in _EQUIPMENT_CONFLICT_REASONS
    ):
        return {"reason": error_detail_reason}
    if application_error_code == ApplicationErrorCode.REVISION_CONFLICT and error_detail_reason == "import_name_conflict":
        suggested_asset_name = public_error_details.get("suggested_name")
        conflicting_source_index = public_error_details.get("source_index")
        if (
            isinstance(suggested_asset_name, str)
            and not any(public_token_character in suggested_asset_name for public_token_character in ("/", "\\", ":"))
            and type(conflicting_source_index) is int
        ):
            return {"reason": error_detail_reason, "suggested_name": suggested_asset_name, "source_index": conflicting_source_index}
    if application_error_code == ApplicationErrorCode.REVISION_CONFLICT and error_detail_reason in (
        "save_as_required",
        "import_settings_changed",
    ):
        return {"reason": error_detail_reason}
    if application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED:
        return _project_write_lookup_reference(public_error_details)
    validation_field_errors = public_error_details.get("fields")
    if application_error_code.public_error_category == ApplicationErrorCategory.VALIDATION and isinstance(validation_field_errors, Mapping):
        validation_errors_by_field = {
            error_field_name: diagnostic_field_value
            for error_field_name, diagnostic_field_value in validation_field_errors.items()
            if error_field_name in public_field_names
            and isinstance(diagnostic_field_value, str)
            and diagnostic_field_value in _FIELD_FAILURE_REASONS
        }
        if validation_errors_by_field:
            return {"fields": validation_errors_by_field}
    if application_error_code == ApplicationErrorCode.INVALID_REQUEST:
        filtered_public_details: dict[str, object] = {}
        if error_detail_reason == "ambiguous_session" and isinstance(
            observing_session_candidates := public_error_details.get("candidates"), list
        ):
            # Only session selector labels belong in a response. Never pass through raw records.
            filtered_public_details["reason"] = error_detail_reason
            filtered_public_details["candidates"] = [
                {
                    error_field_name: observing_session_record.get(error_field_name)
                    for error_field_name in ("id", "observing_date", "location")
                }
                for observing_session_record in observing_session_candidates[:_MAX_PUBLIC_SESSION_CANDIDATE_COUNT]
                if isinstance(observing_session_record, Mapping)
            ]
        for error_field_name in ("location", "validation_type"):
            if diagnostic_field_value := filter_public_token(public_error_details.get(error_field_name)):
                filtered_public_details[error_field_name] = diagnostic_field_value
        if (invalid_field_name := filter_public_token(public_error_details.get("field"))) and invalid_field_name in public_field_names:
            filtered_public_details["field"] = invalid_field_name
        related_field_names = public_error_details.get("related_fields")
        if _is_public_field_pair(related_field_names, public_field_names):
            filtered_public_details["related_fields"] = list(related_field_names)
        return filtered_public_details
    return {}


def build_public_error(
    application_input_error: AstroPhotoError,
    public_field_names: frozenset[str] = frozenset(),
    public_message_locale: str = "en",
) -> dict[str, object]:
    """Build a localized public failure response using only permitted facts.

    Args:
        application_input_error: Application failure to expose safely.
        public_field_names: Field names accepted by the public contract.
        public_message_locale: Message locale, falling back to English for unsupported values.

    Returns:
        Protocol-safe payload with stable identifiers and localized message text.
    """
    public_error_response: dict[str, object] = {
        "code": application_input_error.application_error_code.value,
        "message": translate_public_message(f"errors.{application_input_error.application_error_code.value}", public_message_locale),
    }
    if public_error_details := _select_public_details(application_input_error, public_field_names):
        public_error_response["details"] = public_error_details
    if operation_failure_evidence := application_input_error.failure_diagnostic_evidence:
        if failure_stage_label := filter_diagnostic_label(operation_failure_evidence.failure_observation_stage):
            public_error_response["stage"] = failure_stage_label
        if diagnostic_reason_code := filter_diagnostic_label(operation_failure_evidence.failure_reason_code):
            public_error_response["reason_code"] = diagnostic_reason_code
        if (
            application_input_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED
            and operation_failure_evidence.failure_reason_code == "receipt_invalid"
        ):
            public_error_response["message"] = translate_public_message("errors.WRITE_UNCONFIRMED_RECEIPT_INVALID", public_message_locale)
    return public_error_response
