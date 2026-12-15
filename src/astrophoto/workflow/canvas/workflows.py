"""Validate native file actions and listing receipts at the host boundary."""

from pydantic import ValidationError

from ...core.errors import StorageError
from ...host.workflow_files import workflow_path
from .schemas import WORKFLOW_LIST_OPTIONS


def validate_workflow_command(runtime, payload):
    action = payload["action"]
    if action == "draft_save_as":
        workflow_path(runtime, payload["path"])
        return
    if not action.startswith("workflow_") or action in {"workflow_new", "workflow_run"}:
        return
    if action == "workflow_list":
        try:
            WORKFLOW_LIST_OPTIONS.validate_python(payload, strict=True)
        except ValidationError as exc:
            raise StorageError("INVALID_CANVAS_REQUEST") from exc
        if "folder" in payload:
            workflow_path(runtime, payload["folder"], folder=True)
        return
    workflow_path(runtime, payload.get("path"))
    if action == "workflow_rename":
        workflow_path(runtime, payload.get("new_path"))


def validate_workflow_listing(runtime, payload, reply):
    items = reply.get("items")
    limit = payload.get("limit", 50)
    cursor = reply.get("next_cursor")
    if not isinstance(items, list) or len(items) > limit or "next_cursor" not in reply:
        raise StorageError("WORKFLOW_LIST_INVALID")
    if any(not isinstance(item, dict) for item in items):
        raise StorageError("WORKFLOW_LIST_INVALID")
    if cursor is not None and (not isinstance(cursor, str) or len(items) != limit or items[-1].get("path") != cursor):
        raise StorageError("WORKFLOW_LIST_INVALID")
    if getattr(runtime, "workflow_root", None) is None:
        raise StorageError("WORKFLOW_LIBRARY_UNAVAILABLE")
    for item in items:
        try:
            workflow_path(runtime, item.get("path"))
        except StorageError as exc:
            raise StorageError("WORKFLOW_LIST_INVALID") from exc
