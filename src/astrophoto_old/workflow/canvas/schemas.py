"""Validate canvas envelopes while leaving action parameters to their owners."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter, model_validator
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


DRAFT_READ = {"draft_list", "draft_get", "draft_inspect", "draft_node", "draft_preview"}
DRAFT_WRITE = {"draft_run", "draft_replace", "draft_patch", "draft_update", "draft_save", "draft_save_as"}


class CanvasCommand(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")

    action: Literal[
        "inspect", "find", "node_search", "node_describe", "canvas_list_subgraphs", "canvas_open_subgraph",
        "workflow_list", "workflow_get", "workflow_new", "workflow_open", "workflow_save", "workflow_rename",
        "workflow_delete", "workflow_import", "workflow_run", "node_inspect",
        "draft_preview", "draft_run", "draft_list", "draft_inspect", "draft_get", "draft_node", "draft_update",
        "draft_replace", "draft_patch", "draft_save", "draft_save_as",
    ]

    @model_validator(mode="after")
    def validate_draft(self):
        """Validate online actions separately from file and legacy commands."""
        if self.action not in DRAFT_READ | DRAFT_WRITE:
            return self
        fields = self.model_extra or {}
        allowed = set()
        if self.action != "draft_list":
            allowed.add("canvas_id")
            if not valid_id(fields.get("canvas_id")):
                raise ValueError("Missing canvas ID")
        if self.action == "draft_run":
            allowed.add("revision")
            if not valid_id(fields.get("revision")):
                raise ValueError("Missing draft revision")
        if self.action in {"draft_node", "draft_preview", "draft_update"}:
            allowed.add("node_id")
            if type(fields.get("node_id")) is not int or fields["node_id"] < 0:
                raise ValueError("Invalid node ID")
        for action, key, kind in (("draft_update", "parameters", dict), ("draft_replace", "workflow", dict),
                                  ("draft_patch", "patch", list), ("draft_save_as", "path", str)):
            if self.action == action:
                allowed.add(key)
                if not isinstance(fields.get(key), kind):
                    raise ValueError(f"Invalid {key}")
        if self.action == "draft_save_as":
            allowed.add("overwrite")
            if type(fields.get("overwrite", False)) is not bool:
                raise ValueError("Invalid overwrite")
        if fields.keys() - allowed:
            raise ValueError("Unexpected draft fields")
        return self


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
