"""Resolve host job receipts, targeted cancellation, and task artifacts."""

import asyncio
from collections import OrderedDict
from urllib.parse import urlencode

from pydantic import ValidationError

from ...core.errors import FailureEvidence, StorageError
from ..canvas.schemas import valid_id
from .artifacts import execution_file, registered_output, task_artifacts
from .schemas import NativeCancellation, NativeJob


def execution_evidence(exc, action):
    """Describe a workflow failure consistently for HTTP and direct callers."""
    fallback = {
        "INVALID_REQUEST": ("validate_workflow_request", "validate_input"),
        "WORKFLOW_REQUEST_UNKNOWN": ("resolve_workflow_job", "lookup_missing"),
        "ARTIFACT_NOT_FOUND": ("resolve_workflow_artifact", "lookup_missing"),
        "INVALID_RESPONSE": ("decode_workflow_response", "response_contract_invalid"),
        "STORAGE_NOT_OPEN": ("resolve_workflow_artifact", "storage_not_open"),
        "HOST_JOB_UNAVAILABLE": ("read_host_job", "host_job_interface_unavailable"),
        "JOB_CANCEL_UNAVAILABLE": ("cancel_host_job", "host_job_interface_unavailable"),
    }
    stage, reason = fallback.get(exc.code, (f"workflow_{action}", "handler_exception"))
    return exc.diagnostic or FailureEvidence(stage, reason)


def _workflow_receipt(receipt, request_id):
    if receipt["action"] != "workflow_run":
        raise StorageError("WORKFLOW_REQUEST_UNKNOWN")
    state = receipt["state"]
    task_id = receipt.get("task_id")
    error = receipt.get("error")
    if (state not in {"completed", "rejected", "unconfirmed"}
            or (state == "completed" and task_id != request_id)
            or (task_id is not None and task_id != request_id)
            or (state == "rejected" and (task_id is not None or not isinstance(error, str) or not error))):
        raise StorageError("INVALID_RESPONSE", "Invalid workflow submission receipt")
    return receipt


def _artifact_task(artifact_id):
    task_id, separator, index = artifact_id.partition(":")
    if (not separator or not valid_id(task_id) or not index.isascii() or not index.isdecimal()
            or (len(index) > 1 and index.startswith("0"))):
        raise StorageError("ARTIFACT_NOT_FOUND")
    return task_id


class WorkflowExecution:
    def __init__(self, canvas):
        self.canvas = canvas
        self.cancelled_pending = OrderedDict()

    @staticmethod
    async def _job(host, task_id):
        data = await host.job(task_id)
        if data is None:
            return None
        try:
            job = NativeJob.model_validate(data)
        except ValidationError as exc:
            raise StorageError("INVALID_RESPONSE", "Invalid ComfyUI job response") from exc
        if job.id != task_id:
            raise StorageError("INVALID_RESPONSE", "ComfyUI returned a different job")
        return job

    async def status(self, host, query):
        task_id, request_id = query.task_id, query.request_id
        receipt = None
        if request_id is not None:
            task_id = request_id
            ticket = self.canvas.commands.get(request_id)
            if ticket is not None:
                if ticket.payload["action"] not in {"workflow_run", "draft_run"}:
                    raise StorageError("WORKFLOW_REQUEST_UNKNOWN")
                receipt = _workflow_receipt(self.canvas.receipt(request_id, ticket), request_id)
        # A newer rejected replay can outlive the original submission ticket.
        job = await self._job(host, task_id)
        cancelled = task_id in self.cancelled_pending
        if job is None and receipt is not None and receipt.get("task_id") is None and not cancelled:
            return {**receipt, "request_id": request_id}
        result = {"task_id": task_id, "state": job.status if job else "cancelled" if cancelled else "unknown",
                  "outputs": task_artifacts(task_id, job.outputs) if job else []}
        if request_id is not None:
            result["request_id"] = request_id
        if job and job.execution_error:
            result["error"] = job.execution_error
        return result

    async def cancel(self, host, task_id):
        data = await host.cancel(task_id)
        if data is None:
            raise StorageError("JOB_CANCEL_UNAVAILABLE", "ComfyUI does not expose targeted cancellation")
        try:
            sent = NativeCancellation.model_validate(data).cancelled
        except ValidationError as exc:
            raise StorageError("INVALID_RESPONSE", "Invalid ComfyUI cancellation receipt") from exc
        job = await self._job(host, task_id)
        if sent and job is None:
            # A pending job removed by ComfyUI does not get a history record.
            self.cancelled_pending[task_id] = None
            self.cancelled_pending.move_to_end(task_id)
            if len(self.cancelled_pending) > 256:
                self.cancelled_pending.popitem(last=False)
        return {"task_id": task_id, "cancel_requested": sent,
                "state": job.status if job else "cancelled" if task_id in self.cancelled_pending else "unknown"}

    async def artifact(self, host, artifact_id, storage, *, lifecycle=None):
        task_id = _artifact_task(artifact_id)
        job = await self._job(host, task_id)
        locations = {}
        outputs = task_artifacts(task_id, job.outputs, locations=locations) if job is not None else ()
        item = next((row for row in outputs if row["artifact_id"] == artifact_id), None)
        if item is None:
            raise StorageError("ARTIFACT_NOT_FOUND", "Output is not in this host's job history")
        if artifact_id in locations:
            if storage is None or lifecycle is None:
                raise StorageError("STORAGE_NOT_OPEN")

            def resolve():
                with lifecycle.storage_request() as active:
                    if active is not storage:
                        raise StorageError("STORAGE_NOT_OPEN")
                    return execution_file(active, locations[artifact_id])

            try:
                metadata = await asyncio.to_thread(resolve)
            except StorageError as exc:
                if exc.code not in {"OUTPUT_NOT_FOUND", "SOURCE_NOT_FOUND", "OUTPUT_UNAVAILABLE", "SOURCE_UNREADABLE",
                                    "OPERATION_CANCELLED"}:
                    raise
                return {"metadata": item, "availability": "missing"}
            except OSError:
                return {"metadata": item, "availability": "missing"}
            return {"metadata": {**item, **metadata}, "availability": "available"}
        if "output_id" in item:
            if storage is None:
                raise StorageError("STORAGE_NOT_OPEN")
            try:
                metadata = await asyncio.to_thread(registered_output, storage.library, item["output_id"])
            except StorageError as exc:
                if exc.code not in {"OUTPUT_NOT_FOUND", "SOURCE_NOT_FOUND", "OUTPUT_UNAVAILABLE"}:
                    raise
                return {"metadata": item, "availability": "missing"}
            return {"metadata": {**item, **metadata}, "availability": "available"}
        params = {key: item[key] for key in ("filename", "subfolder", "type")}
        if await host.artifact_available(params):
            return {"metadata": item, "availability": "available", "content_ref": "view?" + urlencode(params)}
        return {"metadata": item, "availability": "missing"}
