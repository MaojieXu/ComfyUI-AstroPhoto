"""Workflow commands, job state and task-scoped outputs from public APIs."""

from typing import Literal

from fastmcp.exceptions import ToolError
from pydantic import StrictBool, StrictStr, ValidationError

from .canvas import dispatch
from .contracts import CanonicalID, HTTPModel, Nonempty
from .http import PublicHTTP


def validate_run_receipt(receipt, request_id):
    expected = str(request_id)
    state = receipt.get("state")
    task_id = receipt.get("task_id")
    if (receipt.get("command_id") != expected or receipt.get("action") != "workflow_run"
            or state not in ("completed", "rejected", "unconfirmed")
            or (state == "completed" and task_id != expected)
            or (task_id is not None and task_id != expected)
            or (state == "rejected" and (task_id is not None or not isinstance(receipt.get("error"), str)
                                         or not receipt["error"]))):
        raise ToolError("INVALID_RESPONSE: invalid workflow submission receipt; check the original host before retrying")


JobState = Literal["pending", "in_progress", "completed", "failed", "cancelled", "unknown"]


class Artifact(HTTPModel):
    artifact_id: Nonempty
    node_id: StrictStr
    media_type: StrictStr
    output_id: CanonicalID | None = None
    cleanup_pending: StrictBool | None = None
    filename: Nonempty | None = None
    subfolder: StrictStr | None = None
    type: Literal["output", "temp"] | None = None


class JobStatus(HTTPModel):
    task_id: CanonicalID
    state: JobState
    outputs: list[Artifact]
    request_id: CanonicalID | None = None


class Cancellation(HTTPModel):
    task_id: CanonicalID
    state: JobState
    cancel_requested: StrictBool


class ArtifactStatus(HTTPModel):
    metadata: Artifact
    availability: Literal["available", "missing"]
    content_ref: Nonempty | None = None


class WorkflowClient(PublicHTTP):
    def __init__(self, canvas):
        super().__init__(canvas.base_url, canvas.transport, session=canvas.session)
        self.canvas = canvas

    async def action(self, name, session_id=None, request_id=None, **fields):
        return await dispatch(self.canvas, await self.canvas.select(session_id),
                              {"action": name, **{key: value for key, value in fields.items() if value is not None}},
                              request_id)

    async def run(self, session_id, target_id, expected_revision, request_id):
        result = await self.action("workflow_run", session_id, request_id, target_id=str(target_id),
                              expected_revision=str(expected_revision))
        validate_run_receipt(result, request_id)
        return {**result, "request_id": str(request_id)}

    async def status(self, task_id=None, request_id=None):
        if (task_id is None) == (request_id is None):
            raise ToolError("INVALID_REQUEST: supply exactly one task_id or request_id")
        expected = str(task_id or request_id)
        params = {"task_id" if task_id is not None else "request_id": expected}
        result = await self.request_object("GET", "workflow/status", params=params)
        try:
            if (request_id is not None and result.get("request_id") != expected
                    or request_id is None and "request_id" in result):
                raise ValueError("workflow status identifies a different request")
            if request_id is not None and result.get("state") in ("unconfirmed", "rejected"):
                validate_run_receipt(result, expected)
            else:
                status = JobStatus.model_validate(result)
                if status.task_id != expected or any(
                    item.artifact_id != f"{expected}:{index}" for index, item in enumerate(status.outputs)
                ):
                    raise ValueError("workflow status identifies a different job or artifact")
        except ValueError:
            raise ToolError("INVALID_RESPONSE: invalid workflow status receipt") from None
        return result

    async def cancel(self, task_id):
        result = await self.request_object("POST", f"workflow/jobs/{task_id}/cancel")
        try:
            cancellation = Cancellation.model_validate(result)
        except ValidationError:
            raise ToolError("INVALID_RESPONSE: invalid workflow cancellation receipt") from None
        if cancellation.task_id != str(task_id):
            raise ToolError("INVALID_RESPONSE: workflow cancellation identifies a different job")
        return result

    async def artifact(self, artifact_id):
        result = await self.request_object("GET", f"workflow/artifacts/{artifact_id}")
        try:
            resolved = ArtifactStatus.model_validate(result)
        except ValidationError:
            raise ToolError("INVALID_RESPONSE: invalid workflow artifact receipt") from None
        if resolved.metadata.artifact_id != artifact_id:
            raise ToolError("INVALID_RESPONSE: workflow artifact receipt identifies a different output")
        return result
