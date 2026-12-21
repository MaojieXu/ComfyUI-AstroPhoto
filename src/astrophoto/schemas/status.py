from datetime import datetime
from typing import Literal

from pydantic import Field

from .common import OutputModel

type ApplicationState = Literal["starting", "ready", "degraded", "stopping"]
type ListenerState = Literal["stopped", "starting", "running", "failed", "stopping"]
type ListenerConfigField = Literal["port", "graceful_shutdown_seconds"]


class StorageStatus(OutputModel):
    status: Literal["opening", "ready", "unavailable", "closing", "closed"]
    instance_id: str | None
    reason_code: str | None = None


class McpStatus(OutputModel):
    status: ListenerState
    reason_code: str | None = None


class Capability(OutputModel):
    available: bool
    reason_code: str | None = None


class PreviewPreferences(OutputModel):
    revision: int
    hover_enabled: bool
    node_auto_preview: bool
    hover_delay_ms: int
    preview_compute_factor: int
    max_edge: int


class Status(OutputModel):
    preview: PreviewPreferences | None = Field(default=None, exclude_if=lambda value: value is None)
    status: ApplicationState
    runtime_id: str
    storage: StorageStatus
    mcp: McpStatus
    capabilities: dict[str, Capability]


class ClientActivity(OutputModel):
    name: str | None
    last_seen: datetime
    active: bool


class ListenerError(OutputModel):
    code: str = Field(pattern="^[A-Z][A-Z0-9_]*$")
    port: int | None = Field(default=None, ge=1, le=65535)
    fields: list[ListenerConfigField] | None = None


class McpDetails(OutputModel):
    status: ListenerState
    transport: Literal["streamable_http"]
    url: str | None
    recent_clients: list[ClientActivity]
    error: ListenerError | None
