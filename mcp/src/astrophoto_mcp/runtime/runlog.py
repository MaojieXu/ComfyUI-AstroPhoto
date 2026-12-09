"""Emit MCP diagnostic events through the host-provided event sink.

The MCP package owns no log file. Every event is handed to the extension in
the same process; a failing sink is counted and never interrupts a tool call.
"""

from __future__ import annotations

import asyncio
import re
import time
from contextlib import asynccontextmanager
from contextvars import ContextVar
from threading import Lock
from typing import Any, Callable
from uuid import uuid4

from fastmcp.server.middleware import Middleware

CODE = re.compile(r"[A-Z][A-Z0-9_]{0,79}")
SAFE_ID = re.compile(r"[0-9a-fA-F-]{32,36}")
_active_call = ContextVar("astrophoto_mcp_call", default=None)
_dispatch_target = ContextVar("astrophoto_mcp_dispatch_target", default=None)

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
              failure_role=None, cause_event_id=None, duration_ms=None, attrs=None, ids=None):
        return {
            "source": source,
            "event_name": event_name,
            "phase": phase,
            "outcome": outcome,
            "stage": stage,
            "reason_code": reason_code,
            "error_code": error_code,
            "failure_role": failure_role,
            "cause_event_id": cause_event_id,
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
        except Exception:
            with self.lock:
                self.losses += 1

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
    _, ids = call
    return call[0], {"trace_id": ids["trace_id"], "mcp_call_id": ids["call_id"]}


def record_request(phase, method, *, started=None, status=None, request_id=None, error=None):
    log, ids = _call_ids()
    if log is None:
        return
    attrs = {"method": method, "http_status": status}
    fields = {"ids": {**ids, "request_id": valid_id(request_id)}}
    if started is not None:
        fields["duration_ms"] = (time.monotonic() - started) * 1000
        if error:
            fields.update(outcome="failed", stage="send_request",
                          reason_code="host_transport_failed",
                          error_code="MCP_HOST_TRANSPORT_FAILED", failure_role="primary")
        elif status is not None and status >= 400:
            fields.update(outcome="rejected", stage="validate_receipt",
                          reason_code="response_contract_invalid",
                          error_code="INVALID_RESPONSE", failure_role="primary")
        else:
            fields["outcome"] = "succeeded"
    log.record("mcp.http", "mcp.http", phase, attrs=attrs, **fields)


def record_operation(operation_id, outcome="accepted"):
    log, ids = _call_ids()
    operation = valid_id(operation_id)
    if log is not None and operation is not None:
        log.record("mcp.http", "operation.receipt", "observed", outcome=outcome,
                   ids={**ids, "operation_id": operation})


def _receipt_outcome(data):
    """Map a public tool receipt to the business outcome it reports."""
    if data.get("connection_state") == "no_candidates":
        return "failed", {"stage": "resolve_host", "reason_code": "host_transport_failed",
                           "error_code": "MCP_HOST_TRANSPORT_FAILED", "failure_role": "primary"}
    states = [data.get("state"), data.get("status")]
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
    reason = "receipt_items_failed" if outcome == "partial" else "tool_handler_exception"
    return outcome, {"stage": "execute_tool", "reason_code": reason,
                     "error_code": "MCP_TOOL_EXECUTION_FAILED", "failure_role": "primary"}


class ToolRunLog(Middleware):
    def __init__(self, log: RunLog):
        self.log = log

    async def on_call_tool(self, context, call_next):
        name = context.message.name
        if name == "call_tool":
            dispatched = []
            token = _dispatch_target.set(dispatched)
            started = time.monotonic()
            try:
                return await call_next(context)
            except Exception:
                if not dispatched:
                    ids = {"trace_id": uuid4().hex, "call_id": str(uuid4())}
                    self.log.record("mcp.tool", "mcp.tool", "started",
                                    ids=ids, attrs={"tool_name": "call_tool"})
                    self.log.record("mcp.tool", "mcp.tool", "finished", outcome="rejected",
                                    stage="resolve_tool", reason_code="tool_not_registered",
                                    error_code="MCP_TOOL_NOT_REGISTERED", failure_role="primary",
                                    duration_ms=(time.monotonic() - started) * 1000,
                                    ids=ids, attrs={"tool_name": "call_tool"})
                raise
            finally:
                _dispatch_target.reset(token)
        dispatched = _dispatch_target.get()
        if dispatched is not None:
            dispatched.append(name)
        ids = {"trace_id": uuid4().hex, "call_id": str(uuid4())}
        token = _active_call.set((self.log, ids))
        started = time.monotonic()
        registered = name if re.fullmatch(r"[a-z][a-z_]{0,79}", name) else "unknown_tool"
        self.log.record("mcp.tool", "mcp.tool", "started", ids=ids, attrs={"tool_name": registered})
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
        except Exception as exc:
            fields.update(outcome="failed", stage="execute_tool", reason_code="tool_handler_exception",
                          error_code="MCP_TOOL_EXECUTION_FAILED", failure_role="primary",
                          attrs={"exception_type": type(exc).__name__})
            raise
        finally:
            self.log.record("mcp.tool", "mcp.tool", "finished",
                            duration_ms=(time.monotonic() - started) * 1000,
                            ids={**ids, **fields.pop("ids", {})},
                            attrs={"tool_name": registered, **fields.pop("attrs", {})},
                            **fields)
            _active_call.reset(token)
