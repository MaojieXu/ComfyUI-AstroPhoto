"""Shared error formatting for the library tools."""

from fastmcp.exceptions import ToolError

from ...api.library.errors import catalog_failure
from ....core.errors import evidence_for


def failure(exc):
    """Return the tool error that describes one failed library call."""
    evidence = evidence_for(exc)
    message, _ = catalog_failure(exc.code, exc.details or {},
                                 {"stage": evidence.stage, "reason_code": evidence.reason_code})
    return ToolError(message)


def unexpected_output(what):
    """Return the tool error for a business result that does not match its declared model."""
    return ToolError(f"INVALID_RESPONSE: AstroPhoto returned an unexpected {what}")
