"""Workflow status queries and the public ComfyUI job contract."""

from typing import Any, Literal

from pydantic import Field, model_validator

from ...api.contract import InputModel, OutputModel
from ..canvas.schemas import CanvasID


class StatusQuery(InputModel):
    task_id: CanvasID | None = None
    request_id: CanvasID | None = None

    @model_validator(mode="after")
    def one_target(self):
        if (self.task_id is None) == (self.request_id is None):
            raise ValueError("Supply exactly one task_id or request_id")
        return self


class NativeJob(OutputModel):
    id: CanvasID
    status: Literal["pending", "in_progress", "completed", "failed", "cancelled"]
    outputs: dict[str, Any] = Field(default_factory=dict)
    execution_error: Any = None

    @model_validator(mode="after")
    def terminal_output_record(self):
        if self.status in {"completed", "failed", "cancelled"} and "outputs" not in self.model_fields_set:
            raise ValueError("The terminal host job is missing its output record")
        return self


class NativeCancellation(OutputModel):
    cancelled: bool
