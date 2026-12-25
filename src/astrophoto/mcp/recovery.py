"""Recovery instructions use declared operation families and public error facts only."""

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.details import build_public_error
from ..core.errors.exceptions import AstroPhotoError

INPUT_FAILURE_RECOVERY_HINTS = {
    "names_required": "Provide names when requesting output schemas.",
    "duplicate_names": "List each operation only once in names.",
    "invalid_reference": "Reference unavailable. Refresh the original selection or query. Reconcile uncertain writes before retrying.",
    "target_required": "Supply id or the exact name.",
    "target_exclusive": "Keep only one of id and name.",
    "search_exclusive": "Search with either q or exact_name.",
    "selector_exclusive": "Use either names or IDs for the indicated role.",
    "camera_required": "Supply camera or camera_id.",
    "empty_patch": "Add at least one changed field alongside id and expected_version.",
    "camera_only": "Omit specifications for non-camera equipment.",
    "equipment_name_not_found": "Check equipment_list with status=all for the intended role, then use its numeric id or exact name.",
    "setup_name_not_found": "Check equipment_setup_list with status=all, then use the numeric id or exact name.",
}


def format_tool_error(
    application_failure_error: AstroPhotoError,
    public_field_names: frozenset[str],
    public_operation_name: str,
) -> dict[str, object]:
    """Build a public tool error with safe operation-specific recovery guidance.

    Args:
        application_failure_error: Application failure crossing the MCP boundary.
        public_field_names: Declared input field names exposed by the operation.
        public_operation_name: Public MCP operation name used for family guidance.

    Returns:
        Sanitized public error payload with a recovery message.
    """
    public_error_payload = build_public_error(application_failure_error, public_field_names)
    public_error_details = public_error_payload.get("details")
    public_error_facts = public_error_details if isinstance(public_error_details, dict) else {}
    if application_failure_error.application_error_code == ApplicationErrorCode.INVALID_REQUEST:
        public_error_payload["message"] = INPUT_FAILURE_RECOVERY_HINTS.get(
            public_error_facts.get("validation_type", ""),
            "Check the inputSchema and correct the arguments.",
        )
    elif application_failure_error.application_error_code == ApplicationErrorCode.WRITE_UNCONFIRMED:
        write_outcome_message = (
            "Write committed but receipt unavailable."
            if public_error_payload.get("reason_code") == "receipt_invalid"
            else "Outcome unknown."
        )
        write_verification_instruction = "Verify using available references"
        if public_operation_name.startswith("equipment_") and "resource_id" in public_error_facts:
            lookup_operation_name = "equipment_setup_get" if public_operation_name.startswith("equipment_setup_") else "equipment_get"
            write_verification_instruction = f"Use {lookup_operation_name} with resource_id as id"
        public_error_payload["message"] = (
            f"{write_outcome_message} {write_verification_instruction} on the original instance. Do not replay the write."
        )
    elif application_failure_error.application_error_code == ApplicationErrorCode.ASSET_FILE_UNAVAILABLE:
        public_error_payload["message"] = (
            "Read asset_files to check the affected file. Do not infer a path or attempt repair without approval."
        )
    elif application_failure_error.application_error_code == ApplicationErrorCode.REVISION_CONFLICT:
        public_error_payload["message"] = "Read the latest version and reconcile the user's edits before writing."

    if public_operation_name.startswith("equipment_"):
        equipment_operation_family = "equipment_setup" if public_operation_name.startswith("equipment_setup_") else "equipment"
        recovery_hint_text = build_equipment_recovery_hint(
            application_failure_error.application_error_code,
            equipment_operation_family,
            public_error_facts,
        )
        if recovery_hint_text:
            public_error_payload["message"] = recovery_hint_text
    return public_error_payload


def build_equipment_recovery_hint(
    application_error_code: ApplicationErrorCode,
    equipment_operation_family: str,
    public_error_facts: dict[str, object],
) -> str | None:
    """Build recovery guidance for declared equipment error families.

    Args:
        application_error_code: Stable application error code.
        equipment_operation_family: Declared equipment or setup operation prefix.
        public_error_facts: Filtered public error detail mapping.

    Returns:
        Recovery hint text, or None when no family-specific hint applies.
    """
    public_failure_reason = public_error_facts.get("reason")
    if application_error_code == ApplicationErrorCode.REVISION_CONFLICT:
        if public_failure_reason == "save_as_required":
            return "Keep the original setup. Confirm a new name and use equipment_setup_create for the changed configuration."
        return f"Read {equipment_operation_family}_get by id and reconcile edits. Do not automatically replace expected_version."
    if application_error_code == ApplicationErrorCode.EQUIPMENT_CONFLICT:
        conflict_recovery_hints: dict[object, str] = {
            "name_taken": (
                f"Check {equipment_operation_family}_list with status=all and exact_name. "
                "Ask whether to use that record or choose another name."
            ),
            "confirmation_invalid": (f"Run {equipment_operation_family}_deletion_impact again and obtain fresh approval before deleting."),
            "in_use": (
                f"Check {equipment_operation_family}_deletion_impact and {equipment_operation_family}_usage. Preserve referenced records."
            ),
            "type_locked": "Check equipment_get and equipment_usage. Keep the referenced equipment type.",
            "inactive_member": "Check equipment_list with status=all. Confirm an active replacement with the user.",
        }
        return conflict_recovery_hints.get(public_failure_reason)
    if application_error_code == ApplicationErrorCode.RESOURCE_NOT_FOUND:
        return f"Check {equipment_operation_family}_list with status=all and confirm the intended record before proceeding."
    if application_error_code == ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED:
        field_failure_mapping = public_error_facts.get("fields")
        if isinstance(field_failure_mapping, dict):
            if field_failure_mapping.get("after") == "invalid_cursor":
                return "Restart the query without after and keep the same filters while paging."
            if "specifications" in field_failure_mapping:
                return INPUT_FAILURE_RECOVERY_HINTS["camera_only"]
            if "missing_equipment" in field_failure_mapping.values():
                return "Check equipment_list with status=all and confirm the device id or exact name for the indicated role."
        return "Check the indicated fields against the operation inputSchema."
    return None
