"""Canvas commands and node comparisons shared by the HTTP routes and the MCP tools."""

from typing import NoReturn
from uuid import uuid4

from pydantic import ValidationError
from pydantic_core import to_jsonable_python

from ...core.errors import FailureEvidence, StorageError
from ...workflow.preview.schemas import Snapshot
from ...workflow.preview.service import get_preview_service, snapshot_graph
from ...workflow.canvas import service as canvas_service
from ...workflow.canvas.schemas import DRAFT_READ, DRAFT_WRITE, valid_id


class CanvasCalls:
    """Drive this host's live ComfyUI pages from inside the process that owns them."""

    def __init__(self, runtime):
        self.runtime = runtime

    def check_binding(self):
        """Require a registered local runtime shared by canvas and workflow calls."""
        if not self.runtime.trusted_local or not self.runtime.routes_registered or not self.runtime.node_registered():
            raise StorageError("HOST_NOT_BOUND", diagnostic=FailureEvidence("resolve_canvas", "canvas_not_registered"))

    async def sessions(self):
        """Return the pages a canvas caller may target."""
        return canvas_service.sessions(self._broker)

    def draft_sessions(self):
        """Exclude incompatible pages from routing but keep them visible to overwrite checks."""
        bridge = self._broker.bridge
        sessions = [key for key in bridge.pages if key in bridge.scoped_node_pages]
        skipped = len(bridge.pages) - len(sessions)
        if skipped and not sessions:
            raise StorageError("CANVAS_REFRESH_REQUIRED")
        return sessions, skipped

    async def canvases(self):
        """Discover open drafts without exposing the transport as a target."""
        pages, skipped = self.draft_sessions()
        result = []
        for session in pages:
            reply = await self.dispatch(session, {"action": "draft_list"})
            if reply["state"] != "completed":
                raise StorageError(canvas_service.receipt_error(reply))
            result.extend(reply["canvases"])
        return {"canvases": result, **({"warning_code": "CANVAS_REFRESH_REQUIRED", "skipped_pages": skipped}
                                     if skipped else {})}

    async def online(self, canvas_id, action, command_id=None, *, on_change=None, **fields):
        """Route a draft operation only to its owning page, without selecting another tab."""
        if (action not in (DRAFT_READ | DRAFT_WRITE) - {"draft_list"} or not valid_id(canvas_id)
                or (action in DRAFT_WRITE and not valid_id(str(command_id)))):
            raise StorageError("INVALID_CANVAS_REQUEST")
        session = await self.page_for(canvas_id)
        notify = (lambda: on_change(session)) if on_change else None
        return await self.dispatch(session, {"action": action, "canvas_id": canvas_id, **fields}, command_id,
                                   on_change=notify)

    async def page_for(self, canvas_id):
        """Resolve an open tab to the page serving its node catalog."""
        pages, _ = self.draft_sessions()
        for session in pages:
            reply = await self.dispatch(session, {"action": "draft_list"})
            if reply["state"] != "completed":
                raise StorageError(canvas_service.receipt_error(reply))
            if any(item["canvas_id"] == canvas_id for item in reply["canvases"]):
                return session
        raise StorageError("CANVAS_TARGET_CHANGED" if pages else "CANVAS_UNAVAILABLE")

    async def dispatch(self, session_id, payload, command_id=None, *, on_change=None):
        """Send one canvas command after the same envelope and path checks its route applies."""
        if command_id is None and isinstance(payload, dict) and payload.get("action") in (
            *DRAFT_READ,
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
        self.check_binding()
        try:
            return await canvas_service.canvas_output(self.runtime, str(output_id))
        except canvas_service.CanvasError as exc:
            raise _refused(exc) from exc
        except StorageError as exc:
            _report(exc, "resolve_canvas_output", "lookup_missing")

    async def _snapshot(self, canvas_id, node_id):
        try:
            reply = await self.online(canvas_id, "draft_preview", node_id=node_id)
        except StorageError as exc:
            _report(exc, "compare_canvas_inputs", "canvas_comparison_rejected")
        if reply["state"] != "completed":
            raise StorageError(canvas_service.receipt_error(reply))
        try:
            body = Snapshot(tab=canvas_id, sequence=reply["sequence"], binning=reply["binning"], graph=reply["graph"])
        except ValidationError as exc:
            raise StorageError("INVALID_RESPONSE", "Invalid draft preview graph") from exc
        return body, reply["revision"]

    async def counts(self, canvas_id, node_id, revision, ports):
        """Count candidates without updating preview pointers or running the algorithm."""
        body, actual = await self._snapshot(canvas_id, node_id)
        if revision != actual:
            raise StorageError("PREVIEW_STALE")
        node = str(node_id)
        with self.runtime.lifecycle.storage_request() as storage:
            service = get_preview_service(storage, self.runtime.previews, canvas_id, node)
            snapshot = snapshot_graph(body), body.binning
            return await service.count_ports(snapshot, canvas_id, node, ports)

    async def preview(self, canvas_id, node_id, port, direction, compare, **view):
        """Resolve the visible draft before borrowing storage for the render."""
        body, revision = await self._snapshot(canvas_id, node_id)
        node = str(node_id)
        with self.runtime.lifecycle.storage_request() as storage:
            service = get_preview_service(storage, self.runtime.previews, canvas_id, node)
            snapshot = service.update(canvas_id, snapshot_graph(body), binning=body.binning, sequence=body.sequence)
            meta, images = await service.observe(snapshot, canvas_id, node, port, direction, compare, **view)
            return dict(meta, canvas_id=canvas_id, node_id=node_id, revision=revision, port=port, direction=direction,
                        stretch=view["mode"], linked=view["linked"], region=view["region"]), images

    async def decide_preview(self, canvas_id, node_id, port, frame_id, best, current, choice, names, command_id, notify):
        """Apply one decision and confirm restoration without holding storage across page calls."""
        result = dict(canvas_id=canvas_id, node_id=node_id, port=port, frame_id=frame_id,
                      state="completed", finished=False, write="skipped")
        node = str(node_id)
        if names:
            info = await self.online(canvas_id, "draft_node", node_id=node_id)
            if info["state"] != "completed":
                raise StorageError(canvas_service.receipt_error(info))
            if not set(names) <= set(info.get("editable_parameters", ())):
                raise StorageError("INVALID_REQUEST", "Only editable parameters can be restored")
        body, revision = await self._snapshot(canvas_id, node_id)
        if names and revision != info["revision"]:
            raise StorageError("PREVIEW_STALE")
        with self.runtime.lifecycle.storage_request() as storage:
            service = get_preview_service(storage, self.runtime.previews, canvas_id, node)
            snapshot = service.update(canvas_id, snapshot_graph(body), binning=body.binning, sequence=body.sequence)
            decision, updates = await service.decide(snapshot, canvas_id, node, port, frame_id,
                                                     best, current, choice, names)
        result.update(decision, revision=revision)
        if not names or not updates:
            return dict(result, finished=bool(names))
        result.update(command_id=command_id)
        try:
            receipt = await self.online(canvas_id, "draft_update", command_id, on_change=notify,
                                        node_id=node_id, parameters=to_jsonable_python(updates))
        except StorageError as exc:
            # Transport uncertainty is represented by a broker receipt, not a dispatch refusal.
            return dict(result, state="rejected", write="rejected", error=exc.code, stage="dispatch_restore")
        result.update(write=receipt["state"], receipt=receipt)
        if receipt["state"] != "completed":
            return dict(result, state=receipt["state"])
        try:
            body, revision = await self._snapshot(canvas_id, node_id)
            with self.runtime.lifecycle.storage_request() as storage:
                service = get_preview_service(storage, self.runtime.previews, canvas_id, node)
                snapshot = service.update(canvas_id, snapshot_graph(body), binning=body.binning, sequence=body.sequence)
                await service.confirm_restore(snapshot, canvas_id, node, port, frame_id, result["best"])
                return dict(result, revision=revision, current=result["best"], finished=True)
        except StorageError as exc:
            return dict(result, error=exc.code, stage="verify_restore")
        except OSError:
            return dict(result, error="OUTPUT_UNAVAILABLE", stage="verify_restore")

    @property
    def _broker(self):
        """Return the canvas broker this host registered for its own runtime."""
        self.check_binding()
        if self.runtime.canvas is None:
            raise _not_registered()
        return self.runtime.canvas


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
