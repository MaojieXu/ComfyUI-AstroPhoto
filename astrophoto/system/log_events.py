"""Registered diagnostic events, correlation ids and allow-listed fields.

This module is the single place that decides which event names, sources,
phases, outcomes, reason codes and attributes can be persisted. The SQLite
schema protects the same shapes again at the storage boundary.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from time import time_ns
from typing import Any
from uuid import UUID, uuid4

from ..core.error_catalog import spec_for

SOURCES = frozenset({
    "host", "host.lifecycle", "host.api", "host.storage", "host.node", "host.siril", "host.preview",
    "mcp.server", "mcp.tool", "mcp.http", "frontend", "diagnostics",
})

PHASES = frozenset({"started", "progress", "finished", "observed"})
OUTCOMES = frozenset({
    "accepted", "succeeded", "failed", "denied", "rejected", "cancelled", "partial",
    "unconfirmed", "deferred", "reported",
})
FAILURE_OUTCOMES = frozenset({"failed", "denied", "rejected", "unconfirmed"})
ROLES = frozenset({"primary", "propagated"})
INITIATORS = frozenset({"user", "agent", "system", "unknown"})
LEVELS = frozenset({"INFO", "WARNING", "ERROR"})
ATTACHMENT_KINDS = frozenset({"siril_output_tail"})

# Every event name the first release can persist, with the sources allowed to emit it.
EVENTS: dict[str, frozenset[str]] = {
    "host.startup": frozenset({"host.lifecycle"}),
    "host.shutdown": frozenset({"host.lifecycle"}),
    "storage.open": frozenset({"host.lifecycle"}),
    "storage.reset": frozenset({"host.lifecycle"}),
    "background.recovered": frozenset({"host.lifecycle", "host.storage"}),
    "http.request": frozenset({"host.api"}),
    "canvas.command": frozenset({"host.api"}),
    "canvas.cache_sync": frozenset({"host.storage"}),
    "node.execute": frozenset({"host.node"}),
    "operation.queued": frozenset({"host.storage"}),
    "operation.transition": frozenset({"host.storage"}),
    "operation.attempt": frozenset({"host.storage"}),
    "operation.item": frozenset({"host.storage"}),
    "history.compact": frozenset({"host.storage"}),
    "preview.job": frozenset({"host.preview"}),
    "preview.cancel": frozenset({"host.preview"}),
    "siril.run": frozenset({"host.siril"}),
    "siril.publish": frozenset({"host.siril"}),
    "logging.records_lost": frozenset({"diagnostics"}),
    "mcp.server": frozenset({"mcp.server"}),
    "mcp.http": frozenset({"mcp.http"}),
    "operation.receipt": frozenset({"mcp.http"}),
    "mcp.tool": frozenset({"mcp.tool"}),
    "frontend.error": frozenset({"frontend"}),
    "notification.presented": frozenset({"frontend"}),
}

# Attribute name to the JSON type persisted for it. ``counts`` is a bounded map of error codes.
ATTR_TYPES: dict[str, dict[str, str]] = {
    "host.startup": {"step": "str"},
    "host.shutdown": {"step": "str"},
    "storage.open": {"step": "str", "occurrences": "int", "first_observed_ms": "int", "last_observed_ms": "int"},
    "background.recovered": {"failure_event_id": "str", "occurrences": "int"},
    "storage.reset": {"step": "str", "moved": "int"},
    "http.request": {"method": "str", "route": "str", "http_status": "int", "threshold_ms": "int"},
    "canvas.command": {"command_id": "str"},
    "canvas.cache_sync": {"occurrences": "int", "first_observed_ms": "int", "last_observed_ms": "int"},
    "node.execute": {
        "source_kind": "str", "input_count": "int", "selected_count": "int", "missing_count": "int",
        "copied_count": "int", "output_file_available": "bool", "catalog_kind": "str",
        "submission_state": "str", "exception_type": "str",
    },
    "operation.queued": {"operation_kind": "str"},
    "operation.transition": {"operation_kind": "str", "operation_phase": "str", "copied_count": "int",
                             "failed_count": "int", "pending_count": "int", "error_counts": "counts"},
    "operation.attempt": {"operation_kind": "str", "operation_phase": "str", "attempt": "int"},
    "operation.item": {"item_index": "int"},
    "history.compact": {"compacted_count": "int", "occurrences": "int",
                        "first_observed_ms": "int", "last_observed_ms": "int"},
    "preview.job": {"preview_state": "str"},
    "preview.cancel": {"preview_state": "str"},
    "siril.run": {"command": "str", "exit_code": "int", "timeout_ms": "int"},
    "siril.publish": {"command": "str"},
    "logging.records_lost": {"queue_full": "int", "write_failure": "int", "shutdown": "int",
                             "invalid_event": "int"},
    "mcp.server": {"step": "str"},
    "mcp.http": {"method": "str", "route": "str", "http_status": "int", "threshold_ms": "int"},
    "operation.receipt": {"operation_kind": "str"},
    "mcp.tool": {"tool_name": "str", "http_status": "int", "threshold_ms": "int",
                  "exception_type": "str"},
    "frontend.error": {"kind": "str", "area": "str", "http_status": "int"},
    "notification.presented": {"kind": "str", "area": "str", "notification_key": "str"},
}

# Confirmed reasons, grouped by the producer that owns them.
REASONS = frozenset({
    # host lifecycle and storage
    "root_not_verified", "legacy_files_present", "unsupported_sqlite", "unsupported_filesystem",
    "store_path_unsafe", "store_lock_held", "store_schema_invalid", "store_io_failed", "store_closing",
    "staged_log_removal_failed", "reset_interrupted", "database_open_failed",
    "storage_path_permission_denied",
    "workspace_offline", "workspace_read_only", "workspace_disabled", "workspace_identity_mismatch",
    "workspace_files_missing", "workspace_access_failed",
    # diagnostics request handling
    "resetting", "request_queue_full", "request_deadline_exceeded", "checkpoint_blocked",
    "report_queue_full", "store_changed", "legacy_diagnostics_root", "store_not_attached",
    # http, mcp and node boundaries
    "runtime_binding_rejected", "authorize_private_route", "handler_exception", "response_contract_invalid",
    "backend_exception", "execute_backend", "validate_input", "authorize", "host_transport_failed",
    "operation_receipt_missing", "tool_handler_exception", "tool_not_registered", "resolve_tool",
    "decode_response", "send_request", "execute_tool", "dispatch_handler", "failure_event_id_unavailable",
    "canvas_message_too_large", "canvas_connection_limit", "canvas_comparison_rejected",
    "canvas_dispatch_rejected", "host_job_interface_unavailable",
    "canvas_receipt_rejected",
    "mcp_host_policy_rejected", "mcp_host_address_missing", "mcp_port_in_use", "mcp_dependency_missing",
    "mcp_code_missing", "mcp_start_failed", "mcp_listener_stopped",
    # node business stages
    "source_file_not_found", "source_folder_missing", "source_collection_not_registered",
    "source_path_not_folder", "source_path_invalid", "source_open_failed", "source_unreadable",
    "asset_not_found", "no_input_files", "selected_files_missing", "selection_empty",
    "selection_invalid", "selection_duplicate", "source_changed", "insufficient_disk_space",
    "file_copy_failed", "publish_outputs", "copy", "temporary_cleanup_failed",
    "invalid_import_settings", "catalog_kind_unsupported",
    "selection_invalid_name", "result_scope_invalid", "storage_not_open", "result_cache_limit_reached",
    "result_cache_busy", "copy_entry_missing", "copy_verification_failed", "copy_path_rejected",
    "result_scope_retired", "result_tab_not_active",
    "asset_location_missing",
    "result_path_unwritable", "prepare_outputs_failed", "staged_output_missing", "storage_closing",
    "result_path_unavailable", "publish_path_missing",
    # domain operations shared by the business lines
    "lookup_missing", "revision_mismatch", "state_conflict", "duplicate_resource",
    "read_failed", "write_failed",
    "batch_item_rejected", "calibration_binding_rejected", "project_association_rejected",
    "preset_camera_mismatch",
    "fits_dependency_unavailable", "fits_no_finite_samples", "fits_channel_count_changed",
    "fits_extension_unsupported", "fits_decode_failed", "quota_exceeded",
    # storage task receipts
    "committed_receipt_not_verified", "receipt_items_failed", "operation_cancelled",
    "operation_receipt_missing_or_invalid", "validate_submission_receipt", "finalize_receipt",
    "reconcile_receipt", "task_failed",
    # siril
    "siril_nonzero_exit", "siril_timeout", "siril_conversion_items_failed", "siril_output_invalid",
    "preview_has_active_readers",
    # frontend
    "component_exception", "response_not_received",
})

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_HEX32 = re.compile(r"[0-9a-f]{32}")
_HEX16 = re.compile(r"[0-9a-f]{16}")
_EVENT_NAME = re.compile(r"[a-z][a-z0-9_.]{0,95}")
_STAGE = re.compile(r"[a-z][a-z0-9_]{0,63}")
_CODE = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
_TEXT = re.compile(r"[^\x00-\x1f\x7f]{1,128}")

MAX_ATTRS_BYTES = 2048
MAX_ATTACHMENT_BYTES = 131072


class LogEventError(ValueError):
    """A producer tried to persist an event the registry does not allow."""


@dataclass(frozen=True, slots=True)
class Attachment:
    """One bounded text attachment stored with its owning failure event."""

    kind: str
    text: str
    original_utf8_bytes: int | None = None

    def payload(self) -> bytes:
        return self.text.encode("utf-8")


@dataclass(frozen=True, slots=True)
class Correlation:
    """Identifiers available where an event is produced."""

    runtime_id: str
    initiator: str = "system"
    user_visible: bool = False
    trace_id: str | None = None
    span_id: str | None = None
    parent_span_id: str | None = None
    prompt_id: str | None = None
    node_id: str | None = None
    operation_id: str | None = None
    request_id: str | None = None
    mcp_call_id: str | None = None
    preview_id: str | None = None
    siril_run_id: str | None = None
    siril_result_id: str | None = None


@dataclass(frozen=True, slots=True)
class EventFields:
    """Outcome, failure evidence and allow-listed facts of one event."""

    outcome: str | None = None
    stage: str | None = None
    duration_ms: int | None = None
    error_code: str | None = None
    reason_code: str | None = None
    failure_role: str | None = None
    cause_event_id: str | None = None
    node_type: str | None = None
    source: str = "host"
    attrs: Mapping[str, Any] = field(default_factory=dict)
    attachment: Attachment | None = None


@dataclass(frozen=True, slots=True)
class LogEvent:
    """One immutable diagnostic event ready for the write queue."""

    event_id: str
    occurred_at_ms: int
    runtime_id: str
    source: str
    event_name: str
    level: str
    phase: str
    initiator: str
    user_visible: bool
    outcome: str | None = None
    stage: str | None = None
    duration_ms: int | None = None
    error_code: str | None = None
    reason_code: str | None = None
    failure_role: str | None = None
    cause_event_id: str | None = None
    node_type: str | None = None
    trace_id: str | None = None
    span_id: str | None = None
    parent_span_id: str | None = None
    prompt_id: str | None = None
    node_id: str | None = None
    operation_id: str | None = None
    request_id: str | None = None
    mcp_call_id: str | None = None
    preview_id: str | None = None
    siril_run_id: str | None = None
    siril_result_id: str | None = None
    attrs_json: str = "{}"
    attachment: Attachment | None = None

    @property
    def attrs(self) -> dict[str, Any]:
        return json.loads(self.attrs_json)

    def encode_size(self) -> int:
        """Approximate queued bytes: the JSON payload plus fixed object overhead."""
        size = len(self.attrs_json) + 384
        if self.attachment is not None:
            size += len(self.attachment.text.encode("utf-8")) + 64
        return size


def new_event_id() -> str:
    return str(uuid4())


def now_ms() -> int:
    return time_ns() // 1_000_000


def _identifier(value: str | None, pattern: re.Pattern, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise LogEventError(f"{name} is not in the registered format")
    return value


def _text(value: str | None, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or _TEXT.fullmatch(value) is None:
        raise LogEventError(f"{name} is not a valid host identifier")
    return value


def _attrs(event_name: str, attrs: Mapping[str, Any]) -> str:
    allowed = ATTR_TYPES[event_name]
    clean: dict[str, Any] = {}
    for key, value in attrs.items():
        kind = allowed.get(key)
        if kind is None:
            raise LogEventError(f"{event_name} has no registered attribute {key}")
        if value is None:
            continue
        if kind == "int":
            if type(value) is not int or value < 0:
                raise LogEventError(f"{event_name}.{key} must be a non-negative integer")
        elif kind == "bool":
            if type(value) is not bool:
                raise LogEventError(f"{event_name}.{key} must be a boolean")
        elif kind == "str":
            if not isinstance(value, str) or not 1 <= len(value) <= 64:
                raise LogEventError(f"{event_name}.{key} must be a short string")
        else:
            if (not isinstance(value, Mapping) or not value or len(value) > 8
                    or any(_CODE.fullmatch(code) is None or type(count) is not int or count < 0
                           for code, count in value.items())):
                raise LogEventError(f"{event_name}.{key} must map registered codes to counts")
            clean[key] = dict(sorted(value.items()))
            continue
        clean[key] = value
    encoded = json.dumps(clean, separators=(",", ":"), sort_keys=True)
    if len(encoded.encode("utf-8")) > MAX_ATTRS_BYTES:
        raise LogEventError(f"{event_name} attributes exceed the event budget")
    return encoded


def _level(event_name: str, phase: str, outcome: str | None, error_code: str | None,
           duration_ms: int | None) -> str:
    if event_name == "mcp.server" and outcome == "failed":
        return "ERROR"
    if error_code:
        level = spec_for(error_code).level
    elif event_name == "logging.records_lost":
        return "WARNING"
    elif phase == "finished" and outcome == "succeeded" and duration_ms is not None and duration_ms >= 1000:
        return "WARNING"
    else:
        return "INFO"
    return level if level in LEVELS else "INFO"


def _attachment(fields: EventFields) -> Attachment | None:
    attachment = fields.attachment
    if attachment is None:
        return None
    if attachment.kind not in ATTACHMENT_KINDS:
        raise LogEventError("attachment kind is not registered")
    payload = attachment.payload()
    if not 1 <= len(payload) <= MAX_ATTACHMENT_BYTES:
        raise LogEventError("attachment is empty or exceeds the event budget")
    if fields.failure_role is None:
        raise LogEventError("attachments belong to failure events")
    size = attachment.original_utf8_bytes
    if size is not None and (type(size) is not int or size < len(payload)):
        raise LogEventError("attachment original size is invalid")
    return attachment


def build_event(name: str, correlation: Correlation, fields: EventFields,
                event_id: UUID | str | None = None, *, phase: str = "finished",
                occurred_at_ms: int | None = None) -> LogEvent:
    """Validate one event against the registry and return its immutable form."""
    allowed_sources = EVENTS.get(name)
    if allowed_sources is None:
        raise LogEventError(f"event name {name} is not registered")
    if fields.source not in allowed_sources or fields.source not in SOURCES:
        raise LogEventError(f"source {fields.source} cannot emit {name}")
    if phase not in PHASES:
        raise LogEventError(f"phase {phase} is not registered")
    if correlation.initiator not in INITIATORS:
        raise LogEventError("initiator is not registered")
    outcome = fields.outcome
    if outcome is not None and outcome not in OUTCOMES:
        raise LogEventError(f"outcome {outcome} is not registered")
    role = fields.failure_role
    if role is not None and role not in ROLES:
        raise LogEventError(f"failure role {role} is not registered")
    stage = fields.stage
    if stage is not None and _STAGE.fullmatch(stage) is None:
        raise LogEventError("stage is not in the registered format")
    error_code = fields.error_code
    if error_code is not None and _CODE.fullmatch(error_code) is None:
        raise LogEventError("error code is not in the registered format")
    reason_code = fields.reason_code
    if reason_code is not None and reason_code not in REASONS:
        raise LogEventError(f"reason {reason_code} is not registered")
    cause = fields.cause_event_id
    if cause is not None and (role != "propagated" or _UUID.fullmatch(str(cause)) is None):
        raise LogEventError("a cause event belongs to a propagated failure")
    if (phase in {"finished", "observed"}) != (outcome is not None):
        raise LogEventError("finished and observed events must carry an outcome")
    if outcome in FAILURE_OUTCOMES or (outcome == "partial" and name != "logging.records_lost"):
        if role is None:
            raise LogEventError("a failure outcome requires a failure role")
    if name == "logging.records_lost":
        if phase != "observed" or outcome != "partial" or role is not None:
            raise LogEventError("record loss is only observed as a partial diagnostic event")
    if role is not None and outcome not in {"failed", "denied", "rejected", "partial", "unconfirmed"}:
        raise LogEventError("a failure role requires a failure outcome")
    if (role is not None or outcome == "reported") and not (stage and error_code and reason_code):
        raise LogEventError("a failure requires stage, error code and reason code")
    if outcome == "reported" and phase != "observed":
        raise LogEventError("an unnumbered upstream failure is only observed")
    if (role == "propagated") != (cause is not None):
        raise LogEventError("only a propagated failure references its cause")
    if fields.duration_ms is not None and (
            type(fields.duration_ms) is not int or fields.duration_ms < 0 or phase != "finished"):
        raise LogEventError("duration belongs to a finished phase")
    if correlation.span_id is not None and correlation.trace_id is None:
        raise LogEventError("a span requires a trace")
    if correlation.parent_span_id is not None and (
            correlation.span_id is None or correlation.parent_span_id == correlation.span_id):
        raise LogEventError("a parent span requires a distinct span")
    if correlation.runtime_id is None:
        raise LogEventError("every event requires the host runtime id")
    attrs = _attrs(name, fields.attrs)
    attachment = _attachment(fields)
    node_type = _text(fields.node_type, "node type")
    duration = fields.duration_ms
    event_uuid = new_event_id() if event_id is None else str(event_id)
    if _UUID.fullmatch(event_uuid) is None:
        raise LogEventError("event id is not a canonical UUID")
    return LogEvent(
        event_id=event_uuid,
        occurred_at_ms=now_ms() if occurred_at_ms is None else occurred_at_ms,
        runtime_id=_identifier(correlation.runtime_id, _UUID, "runtime id") or "",
        source=fields.source,
        event_name=name,
        level=_level(name, phase, outcome, error_code, duration),
        phase=phase,
        initiator=correlation.initiator,
        user_visible=bool(correlation.user_visible),
        outcome=outcome,
        stage=stage,
        duration_ms=duration if phase == "finished" else None,
        error_code=error_code,
        reason_code=reason_code,
        failure_role=role,
        cause_event_id=str(cause) if cause is not None else None,
        node_type=node_type,
        trace_id=_identifier(correlation.trace_id, _HEX32, "trace id"),
        span_id=_identifier(correlation.span_id, _HEX16, "span id"),
        parent_span_id=_identifier(correlation.parent_span_id, _HEX16, "parent span id"),
        prompt_id=_text(correlation.prompt_id, "prompt id"),
        node_id=_text(correlation.node_id, "node id"),
        operation_id=_identifier(correlation.operation_id, _UUID, "operation id"),
        request_id=_identifier(correlation.request_id, _UUID, "request id"),
        mcp_call_id=_identifier(correlation.mcp_call_id, _UUID, "MCP call id"),
        preview_id=_identifier(correlation.preview_id, _UUID, "preview id"),
        siril_run_id=_identifier(correlation.siril_run_id, _HEX32, "Siril run id"),
        siril_result_id=_identifier(correlation.siril_result_id, _UUID, "Siril result id"),
        attrs_json=attrs,
        attachment=attachment,
    )
