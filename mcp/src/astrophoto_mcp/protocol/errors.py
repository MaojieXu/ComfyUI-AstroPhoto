"""Tool errors shared by every MCP domain."""

from fastmcp.exceptions import ToolError


def invalid_response(reason):
    return ToolError('INVALID_RESPONSE: ' + reason)


def confirmation_required(detail):
    return ToolError('CONFIRMATION_REQUIRED: ' + detail)


def user_confirmation_required():
    return ToolError('USER_CONFIRMATION_REQUIRED: request explicit user approval')


def confirmation_expired(detail):
    return ToolError('CONFIRMATION_EXPIRED: ' + detail)
