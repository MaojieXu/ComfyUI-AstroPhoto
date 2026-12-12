"""Shared error formatting for the project tools."""

from fastmcp.exceptions import ToolError

from ...api.errors import safe_fields


def failure(exc):
    """Return the tool error that describes one failed project call."""
    details = exc.details if isinstance(exc.details, dict) else {}
    fields = safe_fields(details)
    for field in ("path", "existing_path"):
        value = details.get(field)
        if exc.code == "REVISION_CONFLICT" and isinstance(value, str) and value.startswith("/"):
            fields[field] = repr(value) if len(value) <= 1024 else repr(value[:1024]) + " [truncated]"
    suffix = "".join(f" {field}={value}" for field, value in sorted(fields.items()))
    if (evidence := exc.diagnostic) is not None:
        suffix += f" stage={evidence.stage} reason_code={evidence.reason_code}"
    return ToolError(f"{exc.code}: AstroPhoto project{suffix}")


def unexpected_output(what):
    """Return the tool error for a business result that does not match its declared model."""
    return ToolError(f"INVALID_RESPONSE: AstroPhoto returned an unexpected {what}")


def unconfirmed(code, what, target="project"):
    """Return the tool error for a write whose receipt could not be verified."""
    return ToolError(f"{code}: {what} may have completed; inspect the original {target} before retrying")
