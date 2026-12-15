"""Native ComfyUI workflow files, frozen submissions, and task-scoped outputs."""

from typing import Annotated
from uuid import UUID

from pydantic import Field, StrictBool

from ..api.canvas import online_action
from ..api.contracts import CanonicalID
from ..protocol.binding import canvas_binding

from ..api import workflow as protocol
from ..protocol.annotations import READ, WRITE_IDEMPOTENT

Path = Annotated[str, Field(min_length=1, max_length=240)]
Revision = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def register_workflow_tools(server, services):
    @server.tool(annotations=READ)
    async def workflow_list(query: Path | None = None, folder: Path | None = None,
                            limit: Annotated[int, Field(ge=1, le=100)] = 50,
                            cursor: Path | None = None, session_id: UUID | None = None) -> dict:
        """List saved native workflow files for the selected ComfyUI page."""
        return await protocol.action(services, "workflow_list", session_id, query=query, folder=folder, limit=limit, cursor=cursor)

    @server.tool(annotations=READ)
    async def workflow_file_get(path: Path, session_id: UUID | None = None) -> dict:
        """Read a saved workflow and its file revision. Use workflow_get for live edits."""
        return await protocol.action(services, "workflow_get", session_id, path=path)

    @server.tool(annotations=WRITE_IDEMPOTENT)
    async def workflow_new(session_id: UUID, request_id: UUID) -> dict:
        """Open an empty workflow in a new tab; the current draft stays open."""
        return await protocol.action(services, "workflow_new", session_id, request_id)

    @server.tool(annotations=WRITE_IDEMPOTENT)
    async def workflow_open(session_id: UUID, path: Path, request_id: UUID) -> dict:
        """Open a saved workflow or focus its existing tab and draft."""
        return await protocol.action(services, "workflow_open", session_id, request_id, path=path)

    @server.tool(annotations={**WRITE_IDEMPOTENT, "destructiveHint": True})
    async def workflow_save(canvas_id: CanonicalID, command_id: CanonicalID) -> dict:
        """Save the active draft to its associated file. Use workflow_save_as for a new draft."""
        return await online_action(canvas_binding(services), canvas_id, "draft_save", command_id)

    @server.tool(annotations={**WRITE_IDEMPOTENT, "destructiveHint": True})
    async def workflow_save_as(canvas_id: CanonicalID, path: Path, command_id: CanonicalID,
                               overwrite: StrictBool = False) -> dict:
        """Save and associate the active tab with a workflow path. Overwrite only by explicit choice."""
        return await online_action(canvas_binding(services), canvas_id, "draft_save_as", command_id,
                                   path=path, overwrite=overwrite)

    @server.tool(annotations={**WRITE_IDEMPOTENT, "destructiveHint": True})
    async def workflow_rename(path: Path, new_path: Path, expected_file_revision: Revision,
                              request_id: UUID, session_id: UUID | None = None) -> dict:
        """Move a closed saved workflow within the library without overwriting a destination."""
        return await protocol.action(services, "workflow_rename", session_id, request_id, path=path, new_path=new_path,
                            expected_file_revision=expected_file_revision)

    @server.tool(annotations={**WRITE_IDEMPOTENT, "destructiveHint": True})
    async def workflow_delete(path: Path, expected_file_revision: Revision,
                              request_id: UUID, session_id: UUID | None = None) -> dict:
        """Delete a closed saved workflow only if its file revision still matches."""
        return await protocol.action(services, "workflow_delete", session_id, request_id, path=path,
                            expected_file_revision=expected_file_revision)

    @server.tool(annotations=WRITE_IDEMPOTENT)
    async def workflow_import(path: Path, workflow: dict, request_id: UUID,
                              session_id: UUID | None = None) -> dict:
        """Store a native ComfyUI graph in a new workflow file."""
        return await protocol.action(services, "workflow_import", session_id, request_id, path=path, workflow=workflow)

    @server.tool(annotations=WRITE_IDEMPOTENT)
    async def workflow_run(session_id: UUID, target_id: UUID, expected_revision: UUID, request_id: UUID) -> dict:
        """Submit one snapshot of the current main graph. Keep request_id to recover the receipt."""
        return await protocol.run(services, session_id, target_id, expected_revision, request_id)

    @server.tool(annotations=READ)
    async def workflow_status(task_id: UUID | None = None, request_id: UUID | None = None) -> dict:
        """Read a host job by task_id, or recover its submission receipt using request_id."""
        return await protocol.status(services, task_id, request_id)

    @server.tool(annotations={**WRITE_IDEMPOTENT, "destructiveHint": True})
    async def workflow_cancel(task_id: UUID) -> dict:
        """Request cancellation of exactly this ComfyUI job."""
        return await protocol.cancel(services, task_id)

    @server.tool(annotations=READ)
    async def artifact_get(artifact_id: Annotated[str, Field(pattern=r"^[0-9a-f-]{36}:[0-9]{1,8}$")]) -> dict:
        """Resolve an output reported by this host job; return its native view reference."""
        return await protocol.artifact(services, artifact_id)
