"""Correlate ComfyUI node executions, failures and submission receipts."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from typing import TYPE_CHECKING
from uuid import UUID

from ..core.errors import FailureEvidence, StorageError
from ..system import runlog
from ..system.log_events import Correlation

if TYPE_CHECKING:
    from comfy_api.latest import io


@dataclass(frozen=True, slots=True)
class ExecutionIdentity:
    """Identifiers of the current node execution that the host actually exposes."""

    prompt_id: str | None
    node_id: str | None
    list_index: int | None
    identity_source: str
    missing: tuple[str, ...]


def read_execution_identity(node) -> ExecutionIdentity:
    """Read prompt, execution node and list index without assuming a host version."""
    prompt_id = node_id = None
    list_index = None
    source = "unavailable"
    try:
        from comfy_execution.utils import get_executing_context

        context = get_executing_context()
    except Exception:
        context = None
    if context is not None:
        prompt_id = context.prompt_id or None
        node_id = context.node_id or None
        list_index = context.list_index
        source = "executing_context"
    hidden = getattr(node, "hidden", None)
    unique_id = getattr(hidden, "unique_id", None) if hidden is not None else None
    if node_id is None and unique_id is not None:
        node_id = str(unique_id)
        source = "hidden_unique_id"
    missing = tuple(name for name, value in (("prompt_id", prompt_id), ("node_id", node_id)) if value is None)
    return ExecutionIdentity(prompt_id, node_id, list_index, source, missing)


def execute_with_diagnostics(cls, node_id: str, invoke: Callable[[], io.NodeOutput], *,
                             format_failure: Callable[[Exception], StorageError], receipt_key: str | None = None) -> io.NodeOutput:
    """Correlate V3 calls and preserve host cancellation and submission receipts."""
    identity = read_execution_identity(cls)
    runtime = getattr(cls, "runtime", None)
    writer = getattr(runtime, "runlog", None)
    correlation = Correlation(
        writer.runtime_id if writer is not None else "00000000-0000-0000-0000-000000000000",
        initiator="user",
        prompt_id=identity.prompt_id,
        node_id=identity.node_id,
    )
    started = monotonic()
    ids = {"node_type": node_id, "prompt_id": identity.prompt_id,
           "node_id": identity.node_id}
    with runlog.context(writer, correlation):
        runlog.record("node.execute", "started", source="host.node", **ids)
        try:
            output = invoke()
            output, attrs = _take_event_attrs(output)
        except Exception as exc:
            failure = format_failure(exc)
            outcome = "cancelled" if failure.code == "OPERATION_CANCELLED" else "failed"
            _record_failure(failure, ids, started, outcome=outcome)
            raise StorageError(failure.code, f"AstroPhoto/{failure.code}: {failure}"[:200],
                               diagnostic=failure.diagnostic) from exc
        except BaseException as exc:
            # ComfyUI uses BaseException for interruption. Preserve its identity for the executor.
            _record_failure(exc, ids, started)
            raise
        receipt = _submission_receipt(output, receipt_key)
        if receipt_key is not None and receipt is None:
            runlog.record(
                "node.execute", "finished", outcome="unconfirmed",
                stage="validate_submission_receipt",
                reason_code="operation_receipt_missing_or_invalid",
                error_code="INVALID_RESPONSE", failure_role="primary",
                duration_ms=(monotonic() - started) * 1000, source="host.node",
                attrs={**attrs, "submission_state": "unconfirmed"}, **ids)
            return output
        runlog.record(
            "node.execute", "finished",
            outcome="accepted" if receipt else "succeeded",
            operation_id=receipt, duration_ms=(monotonic() - started) * 1000,
            source="host.node",
            attrs={**attrs, "submission_state": "accepted" if receipt else "not_applicable"},
            **ids)
        return output


def core_failure_for_host(exc: Exception) -> StorageError:
    """Copy Core failure evidence into the host error payload."""
    if isinstance(exc, StorageError):
        evidence = exc.diagnostic or FailureEvidence("execute_backend", "backend_exception")
        return StorageError(exc.code, f"[failure:{evidence.stage}/{evidence.reason_code}] {exc}",
                            details=exc.details, diagnostic=evidence)
    evidence = FailureEvidence("execute_backend", "backend_exception", {"exception_type": type(exc).__name__})
    return StorageError("INTERNAL_STORAGE_ERROR", "[failure:execute_backend/backend_exception]", diagnostic=evidence)


def _submission_receipt(output, key: str | None) -> str | None:
    """Return the operation id a node's declared receipt key carries, if valid."""
    if key is None or not isinstance(output.ui, dict):
        return None
    value = output.ui.get(key)
    if not isinstance(value, list) or len(value) != 1 or not isinstance(value[0], str):
        return None
    try:
        return value[0] if str(UUID(value[0])) == value[0] else None
    except ValueError:
        return None


def _take_event_attrs(output):
    """Remove the node's private event attributes before the host sees the output."""
    from comfy_api.latest import io

    ui = output.ui if isinstance(output.ui, dict) else None
    if not ui or "astrophoto_event_attrs" not in ui:
        return output, {}
    attrs = ui.get("astrophoto_event_attrs")
    if not isinstance(attrs, dict):
        attrs = {}
    remaining = {key: value for key, value in ui.items() if key != "astrophoto_event_attrs"}
    rebuilt = io.NodeOutput(*output.args, expand=output.expand, ui=remaining or None,
                            block_execution=output.block_execution)
    return rebuilt, attrs


def _record_failure(exc: BaseException, ids: dict, started: float, *, outcome="failed") -> None:
    """Record one node failure with the stage and evidence its owner provided."""
    elapsed = (monotonic() - started) * 1000
    evidence = getattr(exc, "diagnostic", None)
    if type(exc).__name__ == "InterruptProcessingException":
        runlog.record("node.execute", "finished", outcome="cancelled",
                      stage=evidence.stage if isinstance(evidence, FailureEvidence) else "execute_backend",
                      reason_code=evidence.reason_code if isinstance(evidence, FailureEvidence) else None,
                      duration_ms=elapsed, source="host.node", **ids)
        return
    code = exc.code if isinstance(exc, StorageError) else "INTERNAL_STORAGE_ERROR"
    if not isinstance(evidence, FailureEvidence):
        evidence = FailureEvidence("execute_backend", "backend_exception")
    attrs = dict(evidence.observed)
    if not isinstance(exc, StorageError):
        attrs["exception_type"] = type(exc).__name__
    runlog.record("node.execute", "finished", outcome=outcome, stage=evidence.stage,
                  reason_code=evidence.reason_code, error_code=code, failure_role="primary" if outcome == "failed" else None,
                  duration_ms=elapsed, source="host.node", attrs=attrs, **ids)
