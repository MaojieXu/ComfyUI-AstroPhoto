"""Validate canvas envelopes while leaving action parameters to their owners."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter
from typing_extensions import TypedDict


def valid_id(value: object) -> bool:
    try:
        return isinstance(value, str) and str(UUID(value)) == value
    except ValueError:
        return False


def canonical_id(value: str) -> str:
    if not valid_id(value):
        raise ValueError("Expected a canonical UUID")
    return value


CanvasID = Annotated[str, AfterValidator(canonical_id)]


class CanvasCommand(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")

    action: Literal[
        "inspect", "find", "apply", "node_search", "node_describe", "canvas_list_subgraphs", "canvas_open_subgraph",
        "workflow_list", "workflow_get", "workflow_new", "workflow_open", "workflow_save", "workflow_rename",
        "workflow_delete", "workflow_import", "workflow_run", "node_inspect",
    ]


class CanvasEnvelope(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    session_id: CanvasID
    command_id: CanvasID
    payload: CanvasCommand


class CanvasReceipt(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")

    command_id: CanvasID
    state: Literal["completed", "rejected", "partial", "unconfirmed"]


class CreateWorkflow(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    path: str
    content: str


class WorkflowListOptions(TypedDict, total=False):
    query: Annotated[str, Field(min_length=1, max_length=240)]
    cursor: Annotated[str, Field(min_length=1, max_length=240)]
    limit: Annotated[int, Field(ge=1, le=100)]


WORKFLOW_LIST_OPTIONS = TypeAdapter(WorkflowListOptions)
