"""Registered diagnostic events, correlation ids and allow-listed fields.

This module defines the accepted event names, sources, phases, outcomes,
reason codes and attributes.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from time import time_ns
from typing import Any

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
SLOW_QUERY_MS = 2_000
SLOW_HOST_STARTUP_MS = 10_000
ATTACHMENT_KINDS = frozenset({"siril_output_tail"})

# Every event name the first release can persist, with the sources allowed to emit it.
EVENTS: dict[str, frozenset[str]] = {
    "backend.started": frozenset({"host.lifecycle"}),
    "backend.failed": frozenset({"host.lifecycle"}),
    "frontend.started": frozenset({"frontend"}),
    "sidebar.refresh": frozenset({"frontend"}),
    "mcp.started": frozenset({"mcp.server"}),
    "storage.ready": frozenset({"host.lifecycle"}),
    "storage.failed": frozenset({"host.lifecycle"}),
    "host.startup": frozenset({"host.lifecycle"}),
    "host.shutdown": frozenset({"host.lifecycle"}),
    "storage.open": frozenset({"host.lifecycle"}),
    "storage.reset": frozenset({"host.lifecycle"}),
    "asset.change": frozenset({"host.storage"}),
    "project.change": frozenset({"host.storage"}),
    "equipment.change": frozenset({"host.storage"}),
    "background.recovered": frozenset({"host.lifecycle", "host.storage", "host.api"}),
    "http.request": frozenset({"host.api"}),
    "http.poll": frozenset({"host.api"}),
    "canvas.command": frozenset({"host.api"}),
    "canvas.connection": frozenset({"host.api"}),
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
    "siril.software": frozenset({"host.siril"}),
    "siril.publish": frozenset({"host.siril"}),
    "logging.records_lost": frozenset({"diagnostics"}),
    "mcp.server": frozenset({"mcp.server"}),
    "mcp.http": frozenset({"mcp.http"}),
    "mcp.tool": frozenset({"mcp.tool"}),
    "frontend.error": frozenset({"frontend"}),
    "notification.presented": frozenset({"frontend"}),
}

# Attribute name to the JSON type persisted for it. ``counts`` is a bounded map of error codes.
ATTR_TYPES: dict[str, dict[str, str]] = {
    "backend.started": {"comfyui_version": "str", "frontend_version": "str"},
    "backend.failed": {},
    "frontend.started": {},
    "sidebar.refresh": {},
    "mcp.started": {"port": "int"},
    "storage.ready": {},
    "storage.failed": {"exception_type": "str", "os_error_number": "int", "missing_evidence": "str"},
    "host.startup": {"step": "str"},
    "host.shutdown": {"step": "str"},
    "storage.open": {"step": "str", "occurrences": "int", "first_observed_ms": "int", "last_observed_ms": "int"},
    "background.recovered": {"operation": "str", "route": "str", "step": "str", "http_status": "int",
                             "first_request_id": "str",
                             "previous_error_code": "str",
                             "previous_reason_code": "str", "occurrences": "int",
                             "first_observed_ms": "int", "last_observed_ms": "int"},
    "storage.reset": {"step": "str", "moved": "int"},
    "asset.change": {"action": "str", "entity_type": "str", "entity_id": "str",
                     "before": "business_values", "after": "business_values", "redacted_fields": "business_fields",
                     "total_count": "int", "deleted_count": "int", "remaining_count": "int", "removed_file_count": "int",
                     "failed_asset_id": "str", "cleanup_pending": "bool"},
    "project.change": {"action": "str", "entity_type": "str", "entity_id": "str",
                       "project_id": "str", "resource_id": "str", "parent_id": "str",
                       "before": "business_values", "after": "business_values", "redacted_fields": "business_fields",
                       "total_count": "int", "succeeded_count": "int", "failed_count": "int", "item_index": "int"},
    "equipment.change": {"action": "str", "entity_type": "str", "entity_id": "str",
                         "equipment_type": "str", "camera_id": "str",
                         "before": "equipment_fields", "after": "equipment_fields", "redacted_fields": "fields"},
    "http.request": {"method": "str", "route": "str", "http_status": "int", "threshold_ms": "int",
                     "action": "str", "location_id": "str", "submitted_cache_limit_gib": "number",
                     "submitted_quota_bytes": "int", "quota_removed": "bool", "submitted_order": "ids",
                     "order_count": "int", "order_truncated": "bool", "change_name": "bool",
                     "change_enabled": "bool", "change_default": "bool",
                     "submitted_factor": "int", "submitted_width_px": "int", "submitted_height_px": "int",
                     "validation_location": "str", "validation_field": "str", "validation_type": "str",
                     "entity_id": "str", "camera_id": "str"},
    "http.poll": {"route": "str", "http_status": "int", "occurrences": "int",
                  "first_observed_ms": "int", "last_observed_ms": "int"},
    "canvas.command": {"command_id": "str"},
    "canvas.connection": {"session_id": "str", "close_code": "int", "exception_type": "str",
                          "missing_evidence": "str"},
    "canvas.cache_sync": {"occurrences": "int", "first_observed_ms": "int", "last_observed_ms": "int"},
    "node.execute": {
        "source_kind": "str", "input_count": "int", "selected_count": "int", "missing_count": "int",
        "copied_count": "int", "output_file_available": "bool", "catalog_kind": "str",
        "submission_state": "str", "exception_type": "str",
    },
    "operation.queued": {"operation_kind": "str", "total_count": "int", "previous_operation_id": "str"},
    "operation.transition": {"total_count": "int", "operation_kind": "str", "operation_phase": "str", "copied_count": "int",
                             "failed_count": "int", "pending_count": "int", "error_counts": "counts"},
    "operation.attempt": {"item_index": "int", "action": "str", "new_operation_id": "str", "operation_kind": "str", "operation_phase": "str", "attempt": "int"},
    "operation.item": {"item_index": "int"},
    "history.compact": {"occurrences": "int",
                        "first_observed_ms": "int", "last_observed_ms": "int"},
    "preview.job": {"preview_state": "str"},
    "preview.cancel": {"preview_state": "str"},
    "siril.run": {"command": "str", "exit_code": "int", "timeout_ms": "int"},
    "siril.software": {"action": "str", "candidate_count": "int", "available_count": "int",
                       "error_counts": "counts", "exception_type": "str", "missing_evidence": "str"},
    "siril.publish": {"command": "str"},
    "logging.records_lost": {"queue_full": "int", "write_failure": "int", "shutdown": "int",
                             "invalid_event": "int"},
    "mcp.server": {"step": "str"},
    "mcp.http": {"method": "str", "route": "str", "http_status": "int", "threshold_ms": "int"},
    "mcp.tool": {"tool_name": "str", "http_status": "int", "threshold_ms": "int",
                  "exception_type": "str", "arguments_json": "raw_json", "arguments_truncated": "bool"},
    "frontend.error": {"kind": "str", "area": "str", "http_status": "int",
                       "failure_detail": "str", "timeout_ms": "int", "missing_evidence": "str",
                       "operation": "str"},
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
    "backend_exception", "execute_backend", "validate_input", "retired_diagnostics_field",
    "authorize", "host_transport_failed",
    "operation_receipt_missing", "tool_handler_exception", "tool_not_registered", "resolve_tool",
    "decode_response", "send_request", "execute_tool", "dispatch_handler", "host_http_rejected",
    "canvas_message_too_large", "canvas_connection_limit", "canvas_comparison_rejected",
    "canvas_handshake_failed", "canvas_socket_error",
    "canvas_dispatch_rejected", "host_job_interface_unavailable",
    "canvas_receipt_rejected",
    "mcp_host_policy_rejected", "mcp_host_address_missing", "mcp_port_in_use", "mcp_dependency_missing",
    "mcp_code_missing", "mcp_start_failed", "mcp_listener_stopped",
    # node business stages
    "source_file_not_found", "source_folder_missing",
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
    "component_exception", "response_not_received", "clipboard_write_failed",
})

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_HEX32 = re.compile(r"[0-9a-f]{32}")
_HEX16 = re.compile(r"[0-9a-f]{16}")
_EVENT_NAME = re.compile(r"[a-z][a-z0-9_.]{0,95}")
_STAGE = re.compile(r"[a-z][a-z0-9_]{0,63}")
_CODE = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
_TEXT = re.compile(r"[^\x00-\x1f\x7f\ud800-\udfff]{1,128}")

MAX_ATTRS_BYTES = 2048
EQUIPMENT_LOG_FIELDS = {
    "device": frozenset({
        "name", "product_name", "notes", "sensor_model", "pixel_size_um", "sensor_width_mm", "sensor_height_mm",
        "resolution_width_px", "resolution_height_px", "sensor_color", "aperture_mm", "focal_length_mm",
        "accessory_type", "magnification", "back_focus_mm", "filter_type", "center_wavelength_nm",
        "bandwidth_nm", "filter_size",
    }),
    "group": frozenset({"name", "notes", "camera_id", "primary_optics_id", "accessory_id", "filter_ids", "other_ids"}),
    "preset": frozenset({"exposure_seconds", "iso", "gain", "offset", "binning", "readout_mode", "temperature_c"}),
}
_EQUIPMENT_TEXT = re.compile(r"[\w .()+#×-]{1,120}")
_SECRET_LABEL = re.compile(r"\b(?:password|passwd|credential|secret|token|api[ _-]?key|bearer)\b", re.I)


def safe_equipment_value(key: str, value: object) -> bool:
    """Accept bounded diagnostic values and exclude free-form notes and unsafe text."""
    if value is None:
        return True
    if key == "notes":
        return False
    if key.endswith("_ids"):
        return isinstance(value, list) and len(value) <= 50 and all(
            isinstance(item, str) and _UUID.fullmatch(item) for item in value)
    if key.endswith("_id"):
        return isinstance(value, str) and _UUID.fullmatch(value) is not None
    if type(value) is int:
        return value.bit_length() <= 1024
    if type(value) is float:
        return math.isfinite(value)
    return (isinstance(value, str) and _EQUIPMENT_TEXT.fullmatch(value) is not None
            and _SECRET_LABEL.search(value) is None)
BUSINESS_LOG_FIELDS = frozenset({
    "name", "notes", "parent_id", "frame_type", "calibration_state", "master_type", "role",
    "camera_id", "equipment_train_id", "optical_train_id", "filter_id",
    "source_asset_id", "exposure", "exposure_seconds", "iso", "gain",
    "offset", "binning", "readout_mode", "temperature", "temperature_c", "usage", "filter",
    "focal_length", "focal_length_mm", "aperture_mm", "object_name", "equipment_snapshot",
    "filter_state", "filter_snapshot", "camera_snapshot", "binning_confirmed", "type",
})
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
    node_type: str | None = None
    source: str = "host"
    attrs: Mapping[str, Any] = field(default_factory=dict)
    attachment: Attachment | None = None


@dataclass(frozen=True, slots=True)
class LogEvent:
    """One immutable diagnostic event ready for the write queue."""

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
        elif kind == "number":
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise LogEventError(f"{event_name}.{key} must be a finite non-negative number")
        elif kind == "ids":
            if not isinstance(value, list) or len(value) > 32 or any(
                    not isinstance(item, str) or _UUID.fullmatch(item) is None for item in value):
                raise LogEventError(f"{event_name}.{key} must be a bounded list of location IDs")
        elif kind == "bool":
            if type(value) is not bool:
                raise LogEventError(f"{event_name}.{key} must be a boolean")
        elif kind == "str":
            if not isinstance(value, str) or not 1 <= len(value) <= 64:
                raise LogEventError(f"{event_name}.{key} must be a short string")
        elif kind == "raw_json":
            if not isinstance(value, str):
                raise LogEventError(f"{event_name}.{key} must be a string")
        elif kind == "business_values":
            if not isinstance(value, Mapping) or any(
                field not in BUSINESS_LOG_FIELDS or not (
                    safe_equipment_value(field, item) or type(item) is bool and field == "binning_confirmed")
                for field, item in value.items()
            ):
                raise LogEventError(f"{event_name}.{key} contains unsafe business values")
        elif kind == "business_fields":
            if not isinstance(value, list) or any(field not in BUSINESS_LOG_FIELDS for field in value):
                raise LogEventError(f"{event_name}.{key} contains unknown business fields")
        elif kind in {"equipment_fields", "fields"}:
            fields = EQUIPMENT_LOG_FIELDS.get(attrs.get("entity_type"), frozenset())
            valid = (isinstance(value, Mapping) and all(
                field in fields and safe_equipment_value(field, item) for field, item in value.items()
            )) if kind == "equipment_fields" else (
                isinstance(value, list) and len(value) <= len(fields) and all(
                    isinstance(field, str) and field in fields for field in value))
            if not valid:
                raise LogEventError(f"{event_name}.{key} contains invalid equipment fields")
        else:
            if (not isinstance(value, Mapping) or not value or len(value) > 8
                    or any(_CODE.fullmatch(code) is None or type(count) is not int or count < 0
                           for code, count in value.items())):
                raise LogEventError(f"{event_name}.{key} must map registered codes to counts")
            clean[key] = dict(sorted(value.items()))
            continue
        clean[key] = value
    encoded = json.dumps(clean, separators=(",", ":"), sort_keys=True, ensure_ascii=event_name != "equipment.change")
    limit = 16_384 if event_name in {"equipment.change", "asset.change", "project.change"} else MAX_ATTRS_BYTES
    if len(encoded.encode("utf-8")) > limit:
        raise LogEventError(f"{event_name} attributes exceed the event budget")
    return encoded


def _level(event_name: str, phase: str, fields: EventFields) -> str:
    outcome, error_code, duration_ms = fields.outcome, fields.error_code, fields.duration_ms
    if event_name == "mcp.server" and outcome == "failed":
        return "ERROR"
    if event_name in {"http.poll", "canvas.cache_sync"} and error_code == "STORAGE_NOT_OPEN":
        return "WARNING"
    if error_code:
        level = spec_for(error_code).level
    elif event_name == "logging.records_lost":
        return "WARNING"
    elif phase == "finished" and outcome == "succeeded" and duration_ms is not None:
        if event_name == "host.startup":
            threshold_ms = SLOW_HOST_STARTUP_MS
        elif event_name == "http.request" and fields.attrs.get("method") == "GET":
            threshold_ms = SLOW_QUERY_MS
        else:
            threshold_ms = 1_000
        return "WARNING" if duration_ms >= threshold_ms else "INFO"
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


def build_event(name: str, correlation: Correlation, fields: EventFields, *, phase: str = "finished",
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
        raise LogEventError("an upstream failure is only observed")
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
    return LogEvent(
        occurred_at_ms=now_ms() if occurred_at_ms is None else occurred_at_ms,
        runtime_id=_identifier(correlation.runtime_id, _UUID, "runtime id") or "",
        source=fields.source,
        event_name=name,
        level=_level(name, phase, fields),
        phase=phase,
        initiator=correlation.initiator,
        user_visible=bool(correlation.user_visible),
        outcome=outcome,
        stage=stage,
        duration_ms=duration if phase == "finished" else None,
        error_code=error_code,
        reason_code=reason_code,
        failure_role=role,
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
