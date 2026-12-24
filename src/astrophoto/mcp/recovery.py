"""Recovery instructions use declared operation families and public error facts only."""

from ..core.errors.catalog import ApplicationErrorCode
from ..core.errors.details import build_public_error
from ..core.errors.exceptions import AstroPhotoError

_INPUT_HELP = {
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
}


def tool_error(exc: AstroPhotoError, public_fields: frozenset[str], operation: str) -> dict[str, object]:
    error = build_public_error(exc, public_fields)
    details = error.get("details")
    facts = details if isinstance(details, dict) else {}
    if exc.code == ApplicationErrorCode.INVALID_REQUEST:
        error["message"] = _INPUT_HELP.get(facts.get("validation_type", ""), "Check the inputSchema and correct the arguments.")
    elif exc.code == ApplicationErrorCode.WRITE_UNCONFIRMED:
        outcome = "Write committed but receipt unavailable." if error.get("reason_code") == "receipt_invalid" else "Outcome unknown."
        check = "Verify using available references"
        if operation.startswith("equipment_") and "resource_id" in facts:
            lookup = "equipment_setup_get" if operation.startswith("equipment_setup_") else "equipment_get"
            check = f"Use {lookup} with resource_id as id"
        error["message"] = f"{outcome} {check} on the original instance. Do not replay the write."
    elif exc.code == ApplicationErrorCode.ASSET_FILE_UNAVAILABLE:
        error["message"] = "Read asset_files to check the affected file. Do not infer a path or attempt repair without approval."
    elif exc.code == ApplicationErrorCode.REVISION_CONFLICT:
        error["message"] = "Read the latest version and reconcile the user's edits before writing."

    if operation.startswith("equipment_"):
        family = "equipment_setup" if operation.startswith("equipment_setup_") else "equipment"
        if hint := _equipment_help(exc.code, family, facts):
            error["message"] = hint
    return error


def _equipment_help(code: ApplicationErrorCode, family: str, facts: dict[str, object]) -> str | None:
    reason = facts.get("reason")
    if code == ApplicationErrorCode.REVISION_CONFLICT:
        if reason == "save_as_required":
            return "Keep the original setup. Confirm a new name and use equipment_setup_create for the changed configuration."
        return f"Read {family}_get by id and reconcile edits. Do not automatically replace expected_version."
    if code == ApplicationErrorCode.EQUIPMENT_CONFLICT:
        hints: dict[object, str] = {
            "name_taken": f"Check {family}_list with status=all and exact_name. Ask whether to use that record or choose another name.",
            "confirmation_invalid": f"Run {family}_deletion_impact again and obtain fresh approval before deleting.",
            "in_use": f"Check {family}_deletion_impact and {family}_usage. Preserve referenced records.",
            "type_locked": "Check equipment_get and equipment_usage. Keep the referenced equipment type.",
            "inactive_member": "Check equipment_list with status=all. Confirm an active replacement with the user.",
        }
        return hints.get(reason)
    if code == ApplicationErrorCode.RESOURCE_NOT_FOUND:
        return f"Check {family}_list with status=all and confirm the intended record before proceeding."
    if code == ApplicationErrorCode.EQUIPMENT_VALIDATION_FAILED:
        fields = facts.get("fields")
        if isinstance(fields, dict):
            if fields.get("after") == "invalid_cursor":
                return "Restart the query without after and keep the same filters while paging."
            if "specifications" in fields:
                return _INPUT_HELP["camera_only"]
            if "missing_equipment" in fields.values():
                return "Check equipment_list with status=all and confirm the device id or exact name for the indicated role."
        return "Check the indicated fields against the operation inputSchema."
    return None
