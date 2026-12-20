"""Workflow commands, job state and task-scoped outputs from public APIs."""

from typing import Literal

from fastmcp.exceptions import ToolError
from pydantic import StrictInt, StrictBool, StrictStr, ValidationError

from ...core.errors import StorageError
from ..protocol.binding import canvas_binding
from .canvas import dispatch, failure, online_action, select
from .contracts import CanonicalID, HTTPModel, Nonempty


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
    size: StrictInt | None = None
    path: Nonempty | None = None
    port: Nonempty | None = None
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


def workflow_binding(services):
    """Require the native job capability injected by the owning listener."""
    if services is None or services.workflow is None:
        raise ToolError("HOST_NOT_BOUND: the local ComfyUI runtime has no workflow service")
    return services.workflow


async def action(services, name, session_id=None, request_id=None, **fields):
    """Send one command to the selected page using its original request ID."""
    canvas = canvas_binding(services)
    payload = {"action": name, **{key: value for key, value in fields.items() if value is not None}}
    return await dispatch(canvas, await select(canvas, session_id), payload, request_id)


async def run(services, canvas_id, revision, request_id):
    result = await online_action(canvas_binding(services), canvas_id, "draft_run", request_id, revision=revision)
    validate_run_receipt(result, request_id)
    return {**result, "request_id": str(request_id)}


async def status(services, task_id=None, request_id=None):
    if (task_id is None) == (request_id is None):
        raise ToolError("INVALID_REQUEST: supply exactly one task_id or request_id")
    expected = str(task_id or request_id)
    params = {"task_id" if task_id is not None else "request_id": expected}
    try:
        result = await workflow_binding(services).execution_status(params)
    except StorageError as exc:
        raise failure(exc, f"could not read workflow status for {expected}") from exc
    if not isinstance(result, dict):
        raise ToolError("INVALID_RESPONSE: invalid workflow status receipt")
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


async def cancel(services, task_id):
    try:
        result = await workflow_binding(services).execution_cancel(str(task_id))
    except StorageError as exc:
        raise failure(exc, f"check workflow_status for {task_id} before retrying cancellation") from exc
    try:
        cancellation = Cancellation.model_validate(result)
    except ValidationError:
        raise ToolError("INVALID_RESPONSE: invalid workflow cancellation receipt") from None
    if cancellation.task_id != str(task_id):
        raise ToolError("INVALID_RESPONSE: workflow cancellation identifies a different job")
    return result


async def artifact(services, artifact_id):
    try:
        result = await workflow_binding(services).artifact(artifact_id)
    except StorageError as exc:
        raise failure(exc, "could not resolve the requested workflow artifact") from exc
    try:
        resolved = ArtifactStatus.model_validate(result)
    except ValidationError:
        raise ToolError("INVALID_RESPONSE: invalid workflow artifact receipt") from None
    if resolved.metadata.artifact_id != artifact_id:
        raise ToolError("INVALID_RESPONSE: workflow artifact receipt identifies a different output")
    return result
