"""Convert trusted event names and selected diagnostic facts into JSONL."""

import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime

from structlog.processors import JSONRenderer

from ..errors.catalog import ApplicationErrorCode
from ..errors.details import filter_diagnostic_label, filter_public_token
from ..errors.exceptions import AstroPhotoError

_request_log_context: ContextVar[dict[str, object] | None] = ContextVar("astrophoto_log_context", default=None)
_CORRELATION_ID_FIELDS = {"trace_id", "request_id", "operation_id", "mcp_call_id", "prompt_id", "node_id", "preview_id"}
_DIAGNOSTIC_LABEL_FIELDS = {"stage", "reason_code", "phase", "outcome", "tool_name", "action", "error_code", "method"}
_DIAGNOSTIC_METRIC_FIELDS = {"duration_ms", "file_count", "http_status", "failed_count", "occurrences", "size_bytes"}
_LOG_NAME_PATTERN = re.compile(r"[a-z][a-z0-9_.]{0,95}")
_MAX_JSON_SAFE_INTEGER = 2**53 - 1
_json_log_renderer = JSONRenderer(ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def get_current_request_id() -> str | None:
    """Return the active request token when the bound value is a string."""
    bound_request_id = (_request_log_context.get() or {}).get("request_id")
    return bound_request_id if isinstance(bound_request_id, str) else None


@contextmanager
def bind_log_context(**request_correlation_ids: str | int) -> Iterator[None]:
    """Bind allowlisted correlation IDs while restoring nested context changes.

    Args:
        **request_correlation_ids: Correlation values merged into the active request context after allowlist filtering.
    """
    log_context_token = _request_log_context.set(
        {
            **(_request_log_context.get() or {}),
            **{
                log_field_name: log_field_value
                for log_field_name, log_field_value in request_correlation_ids.items()
                if log_field_name in _CORRELATION_ID_FIELDS
            },
        }
    )
    try:
        yield
    finally:
        _request_log_context.reset(log_context_token)


def write_fallback_message(safe_fallback_message: str) -> None:
    """Never re-enter logging while a handler lock is held. Only pass sanitized text.

    Args:
        safe_fallback_message: Sanitized diagnostic text written directly to stderr when available.
    """
    try:
        if sys.stderr is not None:
            sys.stderr.write(f"AstroPhoto: {safe_fallback_message}\n")
    except Exception:
        # A detached desktop console must not interrupt a business operation.
        pass


def render_log_event(log_event_level: str, log_event_fields: dict[str, object], application_runtime_id: str) -> bytes | None:
    """Encode one filtered event as a UTF-8 JSON line.

    Args:
        log_event_level: Log level name used to describe the event severity.
        log_event_fields: Event name, source and diagnostic fields to validate and filter.
        application_runtime_id: Runtime identifier attached to the rendered log entry.

    Returns:
        Bytes including the trailing newline, or None after reporting a sanitized rendering failure.
    """
    try:
        structured_log_event = _build_event_fields(log_event_level, log_event_fields, application_runtime_id)
        return (_json_log_renderer(None, log_event_level, structured_log_event) + "\n").encode("utf-8")
    except Exception as event_rendering_error:
        log_event_name = log_event_fields.get("event")
        safe_event_name = log_event_name if type(log_event_name) is str and _LOG_NAME_PATTERN.fullmatch(log_event_name) else "invalid"
        write_fallback_message(f"stage=render_event event={safe_event_name} exception={type(event_rendering_error).__name__}")
        return None


def _build_event_fields(log_event_level: str, log_event_fields: dict[str, object], application_runtime_id: str) -> dict[str, object]:
    """Build one structured log entry from a trusted event name and source.

    Args:
        log_event_level: Log level name converted to the entry's severity text.
        log_event_fields: Candidate event fields containing a valid event name and source.
        application_runtime_id: Runtime identifier forwarded to safe attribute filtering.
    """
    log_event_name = log_event_fields.get("event")
    if not isinstance(log_event_name, str) or not _LOG_NAME_PATTERN.fullmatch(log_event_name):
        raise ValueError("Invalid diagnostic event name")
    log_event_source = log_event_fields.get("source", "backend")
    if log_event_source not in ("backend", "frontend", "mcp"):
        raise ValueError("Invalid diagnostic source")
    return {
        "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "severity_text": {"WARNING": "WARN", "EXCEPTION": "ERROR"}.get(log_event_level, log_event_level),
        "source": log_event_source,
        "event_name": log_event_name,
        "body": log_event_name.replace(".", " ").replace("_", " ").capitalize(),
        "attributes": _select_safe_attributes(log_event_fields, application_runtime_id),
    }


def _select_safe_attributes(log_event_fields: dict[str, object], application_runtime_id: str) -> dict[str, object]:
    """Project only allowlisted labels, bounded identifiers, and finite metrics.

    Args:
        log_event_fields: Event fields merged over the active request correlation context before filtering.
        application_runtime_id: Runtime identifier always included in the returned attributes.
    """
    combined_log_fields = {**(_request_log_context.get() or {}), **log_event_fields}
    log_event_error = log_event_fields.get("error")
    if isinstance(log_event_error, AstroPhotoError):
        combined_log_fields["error_code"] = log_event_error.application_error_code.value
        if log_event_error.failure_diagnostic_evidence is not None:
            combined_log_fields.update(
                stage=log_event_error.failure_diagnostic_evidence.failure_observation_stage,
                reason_code=log_event_error.failure_diagnostic_evidence.failure_reason_code,
            )
    elif isinstance(log_event_error, BaseException):
        combined_log_fields["error_code"] = ApplicationErrorCode.INTERNAL_ERROR.value

    public_log_attributes: dict[str, object] = {"runtime_id": application_runtime_id}
    source_module_name = combined_log_fields.get("module")
    if isinstance(source_module_name, str) and _LOG_NAME_PATTERN.fullmatch(source_module_name):
        public_log_attributes["component"] = source_module_name
    for log_field_name in _CORRELATION_ID_FIELDS | _DIAGNOSTIC_LABEL_FIELDS:
        filter_field_callback = filter_diagnostic_label if log_field_name in ("stage", "reason_code") else filter_public_token
        if log_field_value := filter_field_callback(combined_log_fields.get(log_field_name)):
            public_log_attributes[log_field_name] = log_field_value
    for log_field_name in ("operation_id", "resource_id"):
        log_field_value = combined_log_fields.get(log_field_name)
        if type(log_field_value) is int and 0 < log_field_value <= _MAX_JSON_SAFE_INTEGER:
            public_log_attributes[log_field_name] = log_field_value
    for metric_field_name in _DIAGNOSTIC_METRIC_FIELDS:
        log_metric_value = combined_log_fields.get(metric_field_name)
        # The closed interval also excludes NaN and both infinities.
        if type(log_metric_value) in (int, float) and 0 <= log_metric_value <= _MAX_JSON_SAFE_INTEGER:
            public_log_attributes[metric_field_name] = log_metric_value

    return public_log_attributes
