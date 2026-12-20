"""Shared error formatting for the equipment and group tools."""

from fastmcp.exceptions import ToolError

from pydantic import ValidationError

from ....core.errors import StorageError, WriteUnconfirmed
from ...protocol.binding import require_library
from ...api.equipment.views import device_view, train_view
from ...api.errors import safe_fields

ACTIONS = {
    ("equipment", "update"): "Update equipment",
    ("train", "update"): "Update equipment group",
    ("equipment", "list"): "List equipment on the bound host",
    ("equipment", "resolve"): "Resolve equipment by name on the bound host",
    ("equipment", "create"): "Create equipment on the bound host",
    ("equipment", "impact"): "Inspect equipment deletion impact on the bound host",
    ("equipment", "delete"): "Delete equipment on the bound host",
    ("train", "list"): "List equipment groups on the bound host",
    ("train", "resolve"): "Resolve an equipment group by name on the bound host",
    ("train", "create"): "Create an equipment group on the bound host",
    ("train", "impact"): "Inspect equipment group deletion impact on the bound host",
    ("train", "delete"): "Delete an equipment group on the bound host",
}


def equipment_error_code(code, fields, kind):
    """Map equipment service errors to the public MCP codes."""
    if code == "EQUIPMENT_VALIDATION_FAILED" and fields.get("name") == "duplicate":
        return "NAME_ALREADY_EXISTS"
    if fields.get("after") == "invalid_cursor":
        return "INVALID_CURSOR"
    if code in ("EQUIPMENT_VERSION_CONFLICT", "REVISION_CONFLICT"):
        return "VERSION_CONFLICT"
    if kind == "train" and "missing_equipment" in fields.values():
        return "NAME_NOT_FOUND"
    if kind == "train" and "duplicate" in fields.values():
        return "DUPLICATE_MEMBER"
    if code == "EQUIPMENT_VALIDATION_FAILED":
        return "INVALID_ARGUMENT"
    return code


def failure(exc, kind, action):
    """Return the tool error that describes one failed equipment call."""
    fields = safe_fields(exc.details)
    code = equipment_error_code(exc.code, fields, kind)
    suffix = "".join(f" {field}={reason}" for field, reason in sorted(fields.items()))
    if (evidence := exc.diagnostic) is not None:
        suffix += f" stage={evidence.stage} reason_code={evidence.reason_code}"
    return ToolError(f"{code}: {ACTIONS[(kind, action)]}{suffix}")


async def update(services, kind, name, changes):
    """Submit once and check the receipt before reporting success."""
    require_library(services)
    if not changes:
        raise ToolError("INVALID_ARGUMENT: provide at least one field to update")
    tool = "equipment_get" if kind == "equipment" else "equipment_group_get"
    new_name = changes.get("name", name)
    message = f"UPDATE_UNCONFIRMED: check {tool} for {name!r} and {new_name!r} before retrying"
    try:
        result = await services.equipment.update(kind, {"name": name, "changes": changes})
    except (WriteUnconfirmed, ValidationError) as exc:
        raise ToolError(message) from exc
    except StorageError as exc:
        if (exc.details or {}).get("reason") == "save_as_required":
            raise ToolError("SAVE_AS_REQUIRED: use equipment_group_create with a new name to preserve existing captures") from exc
        raise failure(exc, kind, "update") from exc
    try:
        view = device_view if kind == "equipment" else train_view
        if result["after"]["name"] != changes.get("name", result["before"]["name"]):
            raise ValueError("Unexpected name")
        return {**view(result["after"]), "changed": result["changed"], "cleared": result["cleared"]}
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ToolError(message) from exc


def unexpected_output(what):
    """Return the tool error for a business result that does not match its declared model."""
    return ToolError(f"INVALID_RESPONSE: AstroPhoto returned an unexpected {what}")


def unconfirmed_create(kind, name, tool):
    """Return the tool error for a create that committed but whose receipt could not be read."""
    what = "equipment" if kind == "equipment" else "equipment group"
    return ToolError(f"CREATE_UNCONFIRMED: the {what} may have been created as {name}; "
                     f"call {tool}(name={name!r}) before retrying")
