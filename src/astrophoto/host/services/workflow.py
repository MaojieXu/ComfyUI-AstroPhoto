"""Access the public ComfyUI job API for the runtime that owns the canvas."""

from contextlib import asynccontextmanager

from pydantic import ValidationError
from yarl import URL

from ...api.security import loopback
from ...core.errors import StorageError
from ...workflow.canvas.schemas import valid_id
from ...workflow.execution.schemas import StatusQuery
from ...workflow.execution.service import execution_evidence
from ..queue import HostQueue


def queue_for(bound_url):
    """Use only the original listener address of this runtime."""
    if not bound_url:
        raise StorageError("HOST_JOB_UNAVAILABLE")
    try:
        origin = URL(bound_url)
        if (origin.scheme != "http" or not origin.host or not loopback(origin.host)
                or not origin.explicit_port or origin.user is not None or origin.password is not None
                or origin.raw_path != "/" or origin.query_string or origin.fragment):
            raise StorageError("HOST_JOB_UNAVAILABLE")
    except ValueError as exc:
        raise StorageError("HOST_JOB_UNAVAILABLE") from exc
    return HostQueue(origin)


class WorkflowCalls:
    """Share execution receipts and cancellation history with the HTTP routes."""

    def __init__(self, canvas, bound_url):
        self._canvas = canvas
        self._bound_url = bound_url

    @asynccontextmanager
    async def _queue(self, action):
        self._canvas.check_binding()
        runtime = self._canvas.runtime
        try:
            if runtime.workflow_execution is None:
                raise StorageError("HOST_JOB_UNAVAILABLE")
            queue = queue_for(self._bound_url)
            try:
                yield runtime.workflow_execution, queue, runtime.storage
            finally:
                await queue.close()
        except StorageError as exc:
            if exc.diagnostic is not None:
                raise
            raise StorageError(exc.code, str(exc), details=exc.details,
                               diagnostic=execution_evidence(exc, action)) from exc

    async def execution_status(self, query):
        """Recover a submission or read one job without requiring an open library."""
        try:
            model = StatusQuery.model_validate(query)
        except ValidationError as exc:
            raise StorageError("INVALID_REQUEST") from exc
        async with self._queue("status") as (execution, queue, _):
            return await execution.status(queue, model)

    async def execution_cancel(self, task_id):
        """Cancel only the named native task and retain its cancellation receipt."""
        if not valid_id(task_id):
            raise StorageError("INVALID_REQUEST")
        async with self._queue("cancel") as (execution, queue, _):
            return await execution.cancel(queue, task_id)

    async def artifact(self, artifact_id):
        """Resolve an artifact within the job history of this host."""
        async with self._queue("artifact") as (execution, queue, storage):
            return await execution.artifact(queue, artifact_id, storage, lifecycle=self._canvas.runtime.lifecycle)
