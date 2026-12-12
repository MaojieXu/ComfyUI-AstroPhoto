"""Canvas commands and node comparisons shared by the HTTP routes and the MCP tools."""

from typing import NoReturn
from uuid import uuid4

from ...core.errors import FailureEvidence, StorageError
from ...workflow.canvas import service as canvas_service


class CanvasCalls:
    """Drive this host's live ComfyUI pages from inside the process that owns them."""

    def __init__(self, runtime):
        self.runtime = runtime
        self.runtime_id = runtime.runtime_instance_id

    def _check_binding(self):
        if self.runtime.runtime_instance_id != self.runtime_id:
            raise StorageError("TARGET_INSTANCE_MISMATCH", diagnostic=FailureEvidence(
                "bind_canvas_runtime", "runtime_binding_rejected"))
        if not self.runtime.trusted_local or not self.runtime.routes_registered or not self.runtime.node_registered():
            raise StorageError("HOST_NOT_BOUND", diagnostic=FailureEvidence("resolve_canvas", "canvas_not_registered"))

    async def sessions(self):
        """Return the pages a canvas caller may target."""
        return canvas_service.sessions(self._broker)

    async def dispatch(self, session_id, payload, command_id=None, *, on_change=None):
        """Send one canvas command after the same envelope and path checks its route applies."""
        if command_id is None and isinstance(payload, dict) and payload.get("action") in (
            "inspect", "find", "node_search", "node_describe", "canvas_list_subgraphs",
            "node_inspect", "workflow_list", "workflow_get",
        ):
            command_id = uuid4()
        body = {"session_id": str(session_id), "command_id": str(command_id), "payload": payload}
        try:
            return await canvas_service.dispatch_command(self.runtime, self._broker, body, on_change=on_change)
        except canvas_service.CanvasError as exc:
            raise _refused(exc) from exc
        except StorageError as exc:
            _report(exc, "validate_workflow_path", "validate_input")

    async def receipt(self, command_id):
        """Return the receipt of one command this host still holds."""
        try:
            return canvas_service.command_receipt(self._broker, str(command_id))
        except canvas_service.CanvasError as exc:
            raise _refused(exc) from exc

    async def output(self, output_id):
        """Resolve one registered workflow output file."""
        self._check_binding()
        try:
            return await canvas_service.canvas_output(self.runtime, str(output_id))
        except canvas_service.CanvasError as exc:
            raise _refused(exc) from exc
        except StorageError as exc:
            _report(exc, "resolve_canvas_output", "lookup_missing")

    async def compare(self, body):
        """Compare one node input with the latest result the same page reports."""
        try:
            return await canvas_service.compare_node(self._broker, self._tuning, body)
        except canvas_service.CanvasError as exc:
            raise _refused(exc) from exc
        except StorageError as exc:
            _report(exc, "compare_canvas_inputs", "canvas_comparison_rejected")

    @property
    def _broker(self):
        """Return the canvas broker this host registered for its own runtime."""
        self._check_binding()
        if self.runtime.canvas is None:
            raise _not_registered()
        return self.runtime.canvas

    @property
    def _tuning(self):
        """Return the node tuning state that belongs to the same runtime."""
        if self.runtime.node_tuning is None:
            raise _not_registered()
        return self.runtime.node_tuning


def _not_registered():
    """Explain that canvas control was never registered for this runtime."""
    return StorageError("CANVAS_UNAVAILABLE", diagnostic=FailureEvidence("resolve_canvas", "canvas_not_registered"))


def _refused(exc):
    """Keep the code and evidence of a canvas request this host refused."""
    return StorageError(exc.code, diagnostic=FailureEvidence(exc.stage, exc.reason))


def _report(exc, stage, reason) -> NoReturn:
    """Report one canvas failure with the evidence a direct caller needs."""
    if exc.diagnostic is not None:
        raise exc
    raise StorageError(exc.code, str(exc), details=exc.details, diagnostic=FailureEvidence(stage, reason)) from exc
