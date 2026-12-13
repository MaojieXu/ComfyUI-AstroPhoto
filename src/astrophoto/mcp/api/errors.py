"""Safe errors from AstroPhoto service calls and mutation receipts."""

from uuid import UUID

from fastmcp.exceptions import ToolError


def canonical_id(value):
    try:
        if isinstance(value, str) and len(value) == 36 and str(UUID(value)) == value:
            return value
    except ValueError:
        pass
    raise ToolError("INVALID_REQUEST: expected a canonical UUID")


def safe_fields(details):
    """Return the bounded field/reason map of a validation error without leaking secrets."""
    fields = details.get("fields") if isinstance(details, dict) else None
    if not isinstance(fields, dict):
        return {}
    result = {}
    for key, value in list(fields.items())[:12]:
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        if not 0 < len(key) <= 40 or not 0 < len(value) <= 40:
            continue
        if not all(character.isalnum() or character in "_.-" for character in key + value):
            continue
        result[key] = value
    return result


class ImportTaskError(ToolError):
    def __init__(self, message, operation_id):
        super().__init__(message)
        self.task = operation_id
        self.operation_id = operation_id


class ImportSchedulingError(ImportTaskError):
    pass


class ImportOutcomeUnknown(ImportTaskError):
    def __init__(self, operation_id):
        super().__init__(
            "IMPORT_OUTCOME_UNKNOWN: submission could not be confirmed. Do not resubmit automatically. "
            f"Check library_import_status(task={operation_id!r}) in the current library before retrying. "
            "If not found, ask the user to verify the task panel and imported files.",
            operation_id)
