"""Convert trusted event names and selected diagnostic facts into JSONL."""

import math
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime

from structlog.processors import JSONRenderer

from ..error_catalog import ErrorCode
from ..error_details import diagnostic_label, public_token
from ..errors import AstroPhotoError

_context: ContextVar[dict[str, str] | None] = ContextVar("astrophoto_log_context", default=None)
_IDS = {"trace_id", "request_id", "operation_id", "mcp_call_id", "prompt_id", "node_id", "preview_id"}
_LABELS = {"stage", "reason_code", "phase", "outcome", "tool_name", "action", "error_code", "method"}
_METRICS = {"duration_ms", "file_count", "http_status", "failed_count", "occurrences", "size_bytes"}
_NAME = re.compile(r"[a-z][a-z0-9_.]{0,95}")
_json = JSONRenderer(ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def current_request_id() -> str | None:
    return (_context.get() or {}).get("request_id")


@contextmanager
def log_context(**ids: str) -> Iterator[None]:
    """Bind only this extension's correlation IDs, including in nested calls."""
    token = _context.set({**(_context.get() or {}), **{key: value for key, value in ids.items() if key in _IDS}})
    try:
        yield
    finally:
        _context.reset(token)


def fallback(message: str) -> None:
    """Never re-enter logging while a handler lock is held. Only pass sanitized text."""
    try:
        if sys.stderr is not None:
            sys.stderr.write(f"AstroPhoto: {message}\n")
    except Exception:
        # A detached desktop console must not interrupt a business operation.
        pass


def render_event(level: str, fields: dict[str, object], runtime_id: str) -> bytes | None:
    """Use the same safety boundary for structlog and confirmed writes."""
    try:
        event = _event_fields(level, fields, runtime_id)
        return (_json(None, level, event) + "\n").encode("utf-8")
    except Exception as exc:
        name = fields.get("event")
        safe_name = name if type(name) is str and _NAME.fullmatch(name) else "invalid"
        fallback(f"stage=render_event event={safe_name} exception={type(exc).__name__}")
        return None


def _event_fields(level: str, fields: dict[str, object], runtime_id: str) -> dict[str, object]:
    """Only scalar, explicitly allowed facts may cross the session export boundary."""
    name = fields.get("event")
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise ValueError("Invalid diagnostic event name")
    source = fields.get("source", "backend")
    if source not in ("backend", "frontend", "mcp"):
        raise ValueError("Invalid diagnostic source")
    facts = {**(_context.get() or {}), **fields}
    error = fields.get("error")
    if isinstance(error, AstroPhotoError):
        facts["error_code"] = error.code.value
        if error.diagnostic is not None:
            facts.update(stage=error.diagnostic.stage, reason_code=error.diagnostic.reason_code)
    elif isinstance(error, BaseException):
        facts["error_code"] = ErrorCode.INTERNAL_ERROR.value

    attrs: dict[str, object] = {"runtime_id": runtime_id}
    module = facts.get("module")
    if isinstance(module, str) and _NAME.fullmatch(module):
        attrs["component"] = module
    for key in _IDS | _LABELS:
        sanitize = diagnostic_label if key in ("stage", "reason_code") else public_token
        if value := sanitize(facts.get(key)):
            attrs[key] = value
    for key in _METRICS:
        value = facts.get(key)
        if type(value) in (int, float) and 0 <= value <= 2**53 - 1 and math.isfinite(value):
            attrs[key] = value

    # Generate a short summary from the event name, never from arbitrary caller text.
    return {
        "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "severity_text": {"WARNING": "WARN", "EXCEPTION": "ERROR"}.get(level, level),
        "source": source,
        "event_name": name,
        "body": name.replace(".", " ").replace("_", " ").capitalize(),
        "attributes": attrs,
    }
