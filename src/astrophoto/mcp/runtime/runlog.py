"""Emit MCP diagnostic events through the host-provided event sink.

The MCP package owns no log file. Every event is handed to the extension in
the same process; a failing sink is counted, reported to the host log and
never interrupts a tool call.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from contextlib import asynccontextmanager
from contextvars import ContextVar
from threading import Lock
from typing import Any, Callable
from uuid import uuid4

from fastmcp.exceptions import NotFoundError, ToolError, ValidationError
from fastmcp.server.middleware import Middleware

from ...core.error_catalog import spec_for
from ...core.errors import StorageError
from ..api.errors import HostResponseError, HostTransportError, ImportOutcomeUnknown, ImportTaskError

CODE = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
SAFE_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_active_call = ContextVar("astrophoto_mcp_call", default=None)
logger = logging.getLogger(__name__)

McpEventSink = Callable[[dict[str, Any]], None]

_TRANSPORT_FAILURES = ("NETWORK_ERROR", "TIMEOUT")


def valid_id(value):
    return value if isinstance(value, str) and SAFE_ID.fullmatch(value) else None


def error_code(error):
    candidate = str(error).partition(":")[0]
    return candidate if CODE.fullmatch(candidate) else "INTERNAL_ERROR"


class RunLog:
    """Queue-free event emitter bound to the host's diagnostic writer."""

    def __init__(self, sink: McpEventSink | None = None):
        self.sink = sink
        self.lock = Lock()
        self.losses = 0

    @staticmethod
    def level(event, phase, outcome) -> str:
        if outcome in {"failed", "unconfirmed"}:
            return "ERROR"
        if outcome in {"rejected", "denied", "partial"}:
            return "WARNING"
        return "INFO"

    @staticmethod
    def event(source, event_name, phase, *, outcome=None, stage=None, reason_code=None, error_code=None,
              failure_role=None, duration_ms=None, attrs=None, ids=None):
        return {
            "source": source,
            "event_name": event_name,
            "phase": phase,
            "outcome": outcome,
            "stage": stage,
            "reason_code": reason_code,
            "error_code": error_code,
            "failure_role": failure_role,
            "duration_ms": None if duration_ms is None else int(round(duration_ms)),
            "attrs": {key: value for key, value in (attrs or {}).items() if value is not None},
            "ids": {key: value for key, value in (ids or {}).items() if value is not None},
        }

    def record(self, source, event_name, phase, **fields):
        self.emit(self.event(source, event_name, phase, **fields))

    def emit(self, record):
        sink = self.sink
        if sink is None:
            return
        try:
            sink(record)
        except Exception as exc:
            with self.lock:
                self.losses += 1
                losses = self.losses
            logger.warning("AstroPhoto MCP could not record %s (%s); %d diagnostic event(s) lost",
                           record.get("event_name"), type(exc).__name__, losses)

    @asynccontextmanager
    async def lifespan(self):
        self.record("mcp.server", "mcp.server", "started", attrs={"step": "start"})
        try:
            yield
        finally:
            self.record("mcp.server", "mcp.server", "finished", outcome="succeeded",
                        attrs={"step": "stop"})


def trace_headers():
    call = _active_call.get()
    return {"traceparent": f"00-{call[1]['trace_id']}-{uuid4().hex[:16]}-01"} if call else {}


def _call_ids():
    call = _active_call.get()
    if call is None:
        return None, {}
    return call


def record_request(method, *, started, status=None, request_id=None, error=None,
                   host_error=None, evidence=None):
    log, ids = _call_ids()
    if log is None or (not error and (status is None or status < 400 or request_id and evidence)):
        return
    attrs = {"method": method, "http_status": status}
    fields = {"ids": {**ids, "request_id": valid_id(request_id)}}
    fields["duration_ms"] = (time.monotonic() - started) * 1000
    if error:
        fields.update(outcome="failed", stage="send_request", reason_code="host_transport_failed",
                      error_code="MCP_HOST_TRANSPORT_FAILED", failure_role="primary")
    else:
        fields.update(_host_failure(status, host_error, evidence, request_id))
    log.record("mcp.http", "mcp.http", "finished", attrs=attrs, **fields)


def _host_failure(status, code, evidence, request_id):
    result = "failed" if status >= 500 else "denied" if status in (401, 403) else "rejected"
    return {
        "outcome": result,
        "stage": (evidence or {}).get("stage", "receive_response"),
        "reason_code": (evidence or {}).get("reason_code", "host_http_rejected"),
        "error_code": code if isinstance(code, str) and CODE.fullmatch(code) else "HTTP_ERROR",
        "failure_role": "propagated" if request_id else "primary",
    }


def _receipt_outcome(data):
    """Map a public tool receipt to the business outcome it reports."""
    states = [data.get("state"), data.get("status")]
    errors = 0
    if data.get("action") in ("bind", "unbind") and data.get("status") in ("preview", "submitted"):
        items = data.get("items") or []
        errors = sum(item.get("error") is not None for item in items)
        if errors:
            states.append("failed" if errors == len(items) else "partial")
    for item in data.get("items") or ():
        if isinstance(item, dict):
            states.append(item.get("status") or item.get("state"))
    outcome = next((value for value in states
                    if isinstance(value, str)
                    and value in {"failed", "partial", "cancelled", "rejected", "unconfirmed"}), None)
    if outcome is None:
        return None, {}
    if outcome == "cancelled":
        return outcome, {}
    if outcome == "unconfirmed":
        return outcome, {"stage": "validate_receipt", "reason_code": "operation_receipt_missing",
                         "error_code": "OPERATION_UNCONFIRMED", "failure_role": "primary"}
    reason = "receipt_items_failed" if errors or outcome == "partial" else "tool_handler_exception"
    return outcome, {"stage": "execute_tool", "reason_code": reason,
                     "error_code": "MCP_TOOL_EXECUTION_FAILED", "failure_role": "primary"}


class ToolRunLog(Middleware):
    def __init__(self, log: RunLog):
        self.log = log

    async def on_call_tool(self, context, call_next):
        name = context.message.name
        if name in {"usage_guide", "list_tool_categories", "list_category_tools", "call_tool"}:
            return await self._record_entry_call(context, call_next)
        ids = {"trace_id": uuid4().hex, "mcp_call_id": str(uuid4())}
        token = _active_call.set((self.log, ids))
        started = time.monotonic()
        registered = name if re.fullmatch(r"[a-z][a-z_]{0,79}", name) else "unknown_tool"
        fields = {"outcome": "succeeded"}
        try:
            result = await call_next(context)
            data = getattr(result, "structured_content", None)
            if isinstance(data, dict):
                operation = valid_id(data.get("operation_id"))
                if operation is not None:
                    fields["ids"] = {"operation_id": operation}
                outcome, evidence = _receipt_outcome(data)
                if outcome is not None:
                    fields.update(outcome=outcome, **evidence)
            return result
        except asyncio.CancelledError:
            fields["outcome"] = "cancelled"
            raise
        except NotFoundError as exc:
            fields.update(outcome="rejected", stage="resolve_tool", reason_code="tool_not_registered",
                          error_code="MCP_TOOL_NOT_REGISTERED", failure_role="primary",
                          attrs={"exception_type": type(exc).__name__})
            raise
        except ValidationError as exc:
            fields.update(outcome="rejected", stage="validate_request", reason_code="validate_input",
                          error_code="INVALID_REQUEST", failure_role="primary",
                          attrs={"exception_type": type(exc).__name__})
            raise
        except HostResponseError as exc:
            fields.update(_host_failure(exc.status, exc.code, exc.evidence, exc.request_id),
                          ids={"request_id": exc.request_id}, attrs={"http_status": exc.status})
            raise
        except HostTransportError as exc:
            code = error_code(exc)
            if code in _TRANSPORT_FAILURES:
                fields.update(outcome="failed", stage="send_request", reason_code="host_transport_failed",
                              error_code="MCP_HOST_TRANSPORT_FAILED", failure_role="propagated",
                              attrs={"exception_type": type(exc).__name__})
            else:
                fields.update(outcome="failed", stage="verify_runtime", reason_code="operation_receipt_missing",
                              error_code=code, failure_role="primary",
                              attrs={"exception_type": type(exc).__name__})
            raise
        except ToolError as exc:
            code = error_code(exc)
            cause = exc.__cause__
            if isinstance(exc, ImportTaskError):
                ids["operation_id"] = valid_id(exc.operation_id)
            if isinstance(cause, StorageError) and (evidence := cause.diagnostic) is not None:
                category = spec_for(cause.code).category
                outcome = "rejected" if category in {"input", "not_found", "conflict"} else "failed"
                if (isinstance(exc, ImportOutcomeUnknown) or code.endswith("_UNCONFIRMED")
                        or (cause.details or {}).get("catalog_state") == "unconfirmed"):
                    outcome = "unconfirmed"
                fields.update(outcome=outcome, stage=evidence.stage, reason_code=evidence.reason_code,
                              error_code=code, failure_role="primary")
            elif isinstance(exc, ImportOutcomeUnknown) or code.endswith("_UNCONFIRMED") or code == "IMPORT_RECEIPT_INVALID":
                fields.update(outcome="unconfirmed", stage="validate_receipt",
                              reason_code="operation_receipt_missing", error_code=code,
                              failure_role="primary",
                              ids={"operation_id": valid_id(getattr(exc, "operation_id", None))},
                              attrs={"exception_type": type(exc).__name__})
            else:
                invalid_response = code == "INVALID_RESPONSE"
                fields.update(outcome="failed", stage="decode_response" if invalid_response else "execute_tool",
                              reason_code="response_contract_invalid" if invalid_response else "tool_handler_exception",
                              error_code=code if invalid_response else "MCP_TOOL_EXECUTION_FAILED", failure_role="primary",
                              attrs={"exception_type": type(exc).__name__})
            raise
        except Exception as exc:
            fields.update(outcome="failed", stage="execute_tool", reason_code="tool_handler_exception",
                          error_code="MCP_TOOL_EXECUTION_FAILED", failure_role="primary",
                          attrs={"exception_type": type(exc).__name__})
            raise
        finally:
            _active_call.reset(token)
            if (fields.get("failure_role") != "propagated"
                    and not (ids.get("operation_id") and fields["outcome"] == "succeeded")):
                self.log.record("mcp.tool", "mcp.tool", "finished",
                                duration_ms=(time.monotonic() - started) * 1000,
                                ids={**ids, **fields.pop("ids", {})},
                                attrs={"tool_name": registered, **fields.pop("attrs", {})},
                                **fields)

    async def _record_entry_call(self, context, call_next):
        """Record one public discovery call and its final outcome."""
        name = context.message.name
        ids = {"trace_id": uuid4().hex, "mcp_call_id": str(uuid4())}
        started = time.monotonic()
        try:
            arguments = json.dumps(context.message.arguments or {}, ensure_ascii=True, separators=(",", ":"))
            attrs = {"tool_name": name, "arguments_json": arguments, "arguments_truncated": False}
            while len(json.dumps(attrs, ensure_ascii=True, separators=(",", ":")).encode("utf-8")) > 2048:
                attrs["arguments_json"] = attrs["arguments_json"][:len(attrs["arguments_json"]) // 2]
                attrs["arguments_truncated"] = True
            self.log.record("mcp.tool", "mcp.tool", "started", ids=ids, attrs=attrs)
        except (TypeError, ValueError, UnicodeError):
            logger.warning("AstroPhoto MCP could not serialize tool arguments for %s", name)
        fields = {"outcome": "succeeded"}
        try:
            result = await call_next(context)
            if getattr(result, "is_error", False):
                fields.update(outcome="failed", stage="execute_tool", reason_code="tool_handler_exception",
                              error_code="MCP_TOOL_EXECUTION_FAILED", failure_role="primary")
            else:
                data = getattr(result, "structured_content", None)
                if isinstance(data, dict):
                    outcome, evidence = _receipt_outcome(data)
                    if outcome is not None:
                        fields.update(outcome=outcome, **evidence)
            return result
        except asyncio.CancelledError:
            fields["outcome"] = "cancelled"
            raise
        except (ValidationError, NotFoundError) as exc:
            fields.update(outcome="rejected", stage="validate_request" if isinstance(exc, ValidationError) else "resolve_tool",
                          reason_code="validate_input" if isinstance(exc, ValidationError) else "tool_not_registered",
                          error_code="INVALID_REQUEST" if isinstance(exc, ValidationError) else "MCP_TOOL_NOT_REGISTERED",
                          failure_role="primary")
            raise
        except ImportTaskError as exc:
            ids["operation_id"] = valid_id(exc.operation_id)
            unknown = isinstance(exc, ImportOutcomeUnknown)
            fields.update(outcome="unconfirmed" if unknown else "failed",
                          stage="validate_receipt" if unknown else "submit_import",
                          reason_code="operation_receipt_missing" if unknown else "write_failed",
                          error_code=error_code(exc), failure_role="propagated")
            raise
        except Exception as exc:
            if name == "call_tool" and isinstance(exc, ToolError) and error_code(exc) == "UNKNOWN_TOOL":
                fields.update(outcome="rejected", stage="resolve_tool", reason_code="tool_not_registered",
                              error_code="MCP_TOOL_NOT_REGISTERED", failure_role="primary")
            else:
                fields.update(outcome="failed", stage="execute_tool", reason_code="tool_handler_exception",
                              error_code="MCP_TOOL_EXECUTION_FAILED", failure_role="primary")
            raise
        finally:
            self.log.record("mcp.tool", "mcp.tool", "finished", ids=ids, attrs={"tool_name": name},
                            duration_ms=(time.monotonic() - started) * 1000, **fields)
